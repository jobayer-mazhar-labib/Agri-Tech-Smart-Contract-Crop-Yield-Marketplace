from django.db import transaction
from django.db.models import Count
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import generics, mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from audit.services import record_event
from common.exceptions import ConflictError
from common.permissions import IsAdminRole

from .models import AgentProfile, User
from .serializers import (
    AgentReviewSerializer, AgentSerializer, LoginResponseSerializer, LoginSerializer,
    RegisterSerializer, UserSerializer,
)


@extend_schema(responses=LoginResponseSerializer, tags=["auth"])
class LoginView(TokenObtainPairView):
    """Exchange username + password for a JWT access/refresh pair."""

    serializer_class = LoginSerializer
    throttle_scope = "login"


@extend_schema(tags=["auth"])
class RefreshView(TokenRefreshView):
    """Exchange a refresh token for a new access token."""


@extend_schema(tags=["auth"], responses={201: UserSerializer})
class RegisterView(generics.CreateAPIView):
    """Create a buyer or field-agent account."""

    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "register"

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        record_event("user.registered", "user", user.id, {"username": user.username, "role": user.role}, actor=user)
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


@extend_schema(tags=["auth"])
class MeView(generics.RetrieveUpdateAPIView):
    """The logged-in user's own profile."""

    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        return self.request.user


# Which review actions are allowed from which current status.
_REVIEW_RULES = {
    "approve": ({AgentProfile.Status.PENDING, AgentProfile.Status.REJECTED, AgentProfile.Status.SUSPENDED},
                AgentProfile.Status.APPROVED),
    "reject": ({AgentProfile.Status.PENDING}, AgentProfile.Status.REJECTED),
    "suspend": ({AgentProfile.Status.APPROVED}, AgentProfile.Status.SUSPENDED),
}


@extend_schema(tags=["agents"])
class AgentViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Administrator view of field agents and the approval workflow."""

    serializer_class = AgentSerializer
    permission_classes = [IsAdminRole]
    search_fields = ["username", "full_name", "agent_profile__region"]
    ordering_fields = ["date_joined", "username"]
    ordering = ["-date_joined"]

    def get_queryset(self):
        queryset = (
            User.objects.filter(role=User.Role.AGENT, agent_profile__isnull=False)
            .select_related("agent_profile")
            .annotate(batch_count=Count("batches", distinct=True))
        )
        wanted = self.request.query_params.get("approval_status")
        if wanted:
            queryset = queryset.filter(agent_profile__approval_status=wanted)
        return queryset

    def _review(self, request, action_name):
        body = AgentReviewSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        allowed_from, new_status = _REVIEW_RULES[action_name]
        with transaction.atomic():
            agent = self.get_object()
            profile = AgentProfile.objects.select_for_update().get(pk=agent.agent_profile.pk)
            if profile.approval_status not in allowed_from:
                raise ConflictError(
                    f"Cannot {action_name} an agent whose status is '{profile.approval_status}'.",
                    code="invalid_agent_transition",
                )
            previous = profile.approval_status
            profile.approval_status = new_status
            profile.review_note = body.validated_data["note"]
            profile.reviewed_by = request.user
            profile.reviewed_at = timezone.now()
            profile.save()
            record_event(
                f"agent.{action_name}", "agent", agent.id,
                {"from": previous, "to": new_status, "note": profile.review_note}, actor=request.user,
            )
        return Response(self.get_serializer(self.get_queryset().get(pk=agent.pk)).data)

    @extend_schema(request=AgentReviewSerializer, responses=AgentSerializer)
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._review(request, "approve")

    @extend_schema(request=AgentReviewSerializer, responses=AgentSerializer)
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        return self._review(request, "reject")

    @extend_schema(request=AgentReviewSerializer, responses=AgentSerializer)
    @action(detail=True, methods=["post"])
    def suspend(self, request, pk=None):
        return self._review(request, "suspend")
