import django_filters
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from common.permissions import IsAdminRole

from .models import AuditLog
from .services import verify_chain


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = [
            "sequence", "timestamp", "actor_id", "actor_username", "action",
            "entity_type", "entity_id", "payload", "prev_hash", "hash",
        ]


class AuditVerifySerializer(serializers.Serializer):
    valid = serializers.BooleanField()
    checked = serializers.IntegerField()
    first_invalid_sequence = serializers.IntegerField(allow_null=True)
    problem = serializers.CharField(allow_null=True)


class AuditLogFilter(django_filters.FilterSet):
    class Meta:
        model = AuditLog
        fields = ["action", "entity_type", "entity_id", "actor_id"]


@extend_schema(tags=["audit"])
class AuditLogViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """Read-only access to the hash-chained audit trail (administrators)."""

    queryset = AuditLog.objects.all()
    serializer_class = AuditLogSerializer
    permission_classes = [IsAdminRole]
    filterset_class = AuditLogFilter
    ordering_fields = ["sequence"]
    ordering = ["-sequence"]
    search_fields = ["action", "entity_id", "actor_username"]

    @extend_schema(responses=AuditVerifySerializer, filters=False)
    @action(detail=False, methods=["get"], pagination_class=None, filter_backends=[])
    def verify(self, request):
        """Recompute the whole chain and report whether it is intact."""
        return Response(verify_chain())
