import django_filters
from django.conf import settings
from django.db import IntegrityError, transaction
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from audit.services import record_event
from common.exceptions import ConflictError
from common.permissions import IsAdminRole, IsAgent, IsAgentOrAdmin, is_admin

from . import grading
from .models import CropBatch, CropPhoto
from .serializers import (
    CropBatchSerializer, CropPhotoSerializer, CropPhotoUploadSerializer, ManualGradeSerializer,
)


class CropBatchFilter(django_filters.FilterSet):
    crop_name = django_filters.CharFilter(lookup_expr="iexact")
    region = django_filters.CharFilter(lookup_expr="iexact")
    updated_since = django_filters.IsoDateTimeFilter(field_name="updated_at", lookup_expr="gt")
    is_listed = django_filters.BooleanFilter(field_name="listing", lookup_expr="isnull", exclude=True)

    class Meta:
        model = CropBatch
        fields = ["crop_name", "region", "grade", "grading_status", "agent"]


@extend_schema(tags=["batches"])
class CropBatchViewSet(viewsets.ModelViewSet):
    """Crop batches. Agents see and manage their own; administrators see all."""

    serializer_class = CropBatchSerializer
    filterset_class = CropBatchFilter
    search_fields = ["crop_name", "batch_code", "region"]
    ordering_fields = ["created_at", "updated_at", "harvest_date", "price_per_kg"]
    ordering = ["-created_at"]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_permissions(self):
        if self.action == "create":
            return [IsAgent()]
        if self.action in ("publish", "manual_grade"):
            return [IsAdminRole()]
        return [IsAgentOrAdmin()]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return CropBatch.objects.none()  # only while generating API docs
        if getattr(self, "swagger_fake_view", False):
            return CropBatch.objects.none()  # schema generation only
        queryset = CropBatch.objects.select_related("agent", "listing").prefetch_related("photos", "gradings")
        user = self.request.user
        if not is_admin(user):
            queryset = queryset.filter(agent=user)  # agents never see other agents' batches
        return queryset

    def _fresh(self, batch) -> dict:
        return self.get_serializer(self.get_queryset().get(pk=batch.pk)).data

    def _require_unlocked(self, batch):
        if batch.is_listed:
            raise ConflictError(
                "This batch is already on the marketplace and can no longer be changed.", code="batch_locked"
            )

    # --- create (idempotent) ------------------------------------------------
    @extend_schema(
        responses={
            201: CropBatchSerializer,
            200: OpenApiResponse(CropBatchSerializer, description="Same client_uuid was already synced; existing batch returned."),
        }
    )
    def create(self, request, *args, **kwargs):
        profile = getattr(request.user, "agent_profile", None)
        if profile is None or not profile.is_approved:
            raise PermissionDenied("Your agent account is not approved yet.", code="agent_not_approved")

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        client_uuid = serializer.validated_data["client_uuid"]

        existing = CropBatch.objects.filter(agent=request.user, client_uuid=client_uuid).first()
        if existing is None:
            try:
                with transaction.atomic():
                    batch = serializer.save(agent=request.user)
                    record_event(
                        "batch.created", "batch", batch.id,
                        {"batch_code": batch.batch_code, "crop_name": batch.crop_name,
                         "quantity_kg": batch.quantity_kg, "price_per_kg": batch.price_per_kg},
                        actor=request.user,
                    )
                return Response(self._fresh(batch), status=status.HTTP_201_CREATED)
            except IntegrityError:
                # Two retries of the same request raced each other; the other one won.
                existing = CropBatch.objects.get(agent=request.user, client_uuid=client_uuid)
        return Response(self._fresh(existing), status=status.HTTP_200_OK)

    def perform_update(self, serializer):
        self._require_unlocked(serializer.instance)
        with transaction.atomic():
            batch = serializer.save()
            record_event("batch.updated", "batch", batch.id, serializer.validated_data, actor=self.request.user)

    def perform_destroy(self, batch):
        self._require_unlocked(batch)
        with transaction.atomic():
            record_event("batch.deleted", "batch", batch.id, {"batch_code": batch.batch_code}, actor=self.request.user)
            files = [photo.image for photo in batch.photos.all()]
            batch.delete()
        for image in files:
            image.delete(save=False)

    # --- photos ---------------------------------------------------------------
    @extend_schema(
        request={"multipart/form-data": CropPhotoUploadSerializer},
        responses={201: CropBatchSerializer, 200: CropBatchSerializer},
    )
    @action(detail=True, methods=["post"], parser_classes=[MultiPartParser, FormParser])
    def photos(self, request, pk=None):
        """Upload one photo (repeat for more). The whole updated batch is
        returned, including the AI grade when grading succeeded."""
        batch = self.get_object()
        body = CropPhotoUploadSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        client_uuid = body.validated_data["client_uuid"]

        if batch.photos.filter(client_uuid=client_uuid).exists():
            return Response(self._fresh(batch), status=status.HTTP_200_OK)  # retry of a finished upload

        self._require_unlocked(batch)
        if batch.photos.count() >= settings.MAX_PHOTOS_PER_BATCH:
            raise ConflictError(
                f"A batch can have at most {settings.MAX_PHOTOS_PER_BATCH} photos.", code="photo_limit_reached"
            )
        image = body.validated_data["image"]
        photo = CropPhoto(batch=batch, client_uuid=client_uuid, captured_at=body.validated_data.get("captured_at"))
        photo._image_format = image.detected_format
        try:
            with transaction.atomic():
                photo.image = image
                photo.save()
        except IntegrityError:
            return Response(self._fresh(batch), status=status.HTTP_200_OK)

        grading.grade_photo(photo)  # never raises; failures are stored on the batch
        return Response(self._fresh(batch), status=status.HTTP_201_CREATED)

    @extend_schema(request=None, responses={204: None})
    @action(detail=True, methods=["delete"], url_path=r"photos/(?P<photo_id>[0-9a-fA-F-]{36})")
    def delete_photo(self, request, pk=None, photo_id=None):
        batch = self.get_object()
        self._require_unlocked(batch)
        photo = batch.photos.filter(pk=photo_id).first()
        if photo is None:
            return Response(status=status.HTTP_204_NO_CONTENT)  # already gone: deleting twice is fine
        image = photo.image
        photo.delete()
        image.delete(save=False)
        grading.recompute_batch_grade(batch)
        return Response(status=status.HTTP_204_NO_CONTENT)

    # --- grading ---------------------------------------------------------------
    @extend_schema(request=None, responses=CropBatchSerializer)
    @action(detail=True, methods=["post"])
    def grade(self, request, pk=None):
        """Retry AI grading for photos that have no successful result yet."""
        batch = self.get_object()
        self._require_unlocked(batch)
        if not batch.photos.exists():
            raise ConflictError("Upload at least one photo before grading.", code="no_photos")
        try:
            if grading.get_grader() is None:
                raise ConflictError("AI grading is disabled on this server.", code="ai_disabled")
        except grading.GraderUnavailable:
            pass  # grade_pending_photos records the failure on the batch
        grading.grade_pending_photos(batch)
        return Response(self._fresh(batch))

    @extend_schema(request=ManualGradeSerializer, responses=CropBatchSerializer)
    @action(detail=True, methods=["post"], url_path="manual-grade", parser_classes=[JSONParser])
    def manual_grade(self, request, pk=None):
        """Administrator override, stored with source="manual" so it can never
        be mistaken for a model prediction."""
        batch = self.get_object()
        self._require_unlocked(batch)
        body = ManualGradeSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        grading.set_manual_grade(batch, body.validated_data["grade"], body.validated_data["note"], request.user)
        return Response(self._fresh(batch))

    # --- marketplace ------------------------------------------------------------
    @extend_schema(request=None, responses={201: OpenApiResponse(description="The new listing (same shape as GET /marketplace/listings/{id}/).")})
    @action(detail=True, methods=["post"])
    def publish(self, request, pk=None):
        """Put an eligible batch on the marketplace."""
        from marketplace.serializers import ListingSerializer
        from marketplace.services import publish_batch

        listing = publish_batch(self.get_object(), actor=request.user)
        return Response(ListingSerializer(listing, context={"request": request}).data, status=status.HTTP_201_CREATED)
