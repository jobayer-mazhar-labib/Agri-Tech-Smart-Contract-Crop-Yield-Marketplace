from drf_spectacular.utils import extend_schema
from rest_framework import mixins, serializers, viewsets

from common.permissions import IsBuyerOrAdmin, is_admin

from .models import EscrowAccount, EscrowEntry


class EscrowEntrySerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.display_name", default="", read_only=True)

    class Meta:
        model = EscrowEntry
        fields = ["id", "entry_type", "from_state", "to_state", "amount", "actor_name", "note", "audit_sequence", "created_at"]


class EscrowAccountSerializer(serializers.ModelSerializer):
    order_id = serializers.UUIDField(read_only=True)
    order_code = serializers.CharField(source="order.order_code")
    order_status = serializers.CharField(source="order.status")
    buyer_name = serializers.CharField(source="order.buyer.display_name")
    crop_name = serializers.CharField(source="order.listing.batch.crop_name")
    held_amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    is_simulated = serializers.SerializerMethodField()
    entries = EscrowEntrySerializer(many=True)

    class Meta:
        model = EscrowAccount
        fields = [
            "id", "order_id", "order_code", "order_status", "buyer_name", "crop_name",
            "amount", "held_amount", "currency", "state", "is_simulated", "entries", "created_at", "updated_at",
        ]

    def get_is_simulated(self, escrow) -> bool:
        return True  # always: this project never touches real money


@extend_schema(tags=["escrow"])
class EscrowAccountViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Read-only simulated escrow ledger. Buyers see their own; administrators
    see all. States only change through the order endpoints."""

    serializer_class = EscrowAccountSerializer
    permission_classes = [IsBuyerOrAdmin]
    filterset_fields = ["state", "order"]
    ordering_fields = ["created_at", "amount"]
    ordering = ["-created_at"]
    search_fields = ["order__order_code"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return EscrowAccount.objects.none()  # only while generating API docs
        if getattr(self, "swagger_fake_view", False):
            return EscrowAccount.objects.none()  # schema generation only
        queryset = EscrowAccount.objects.select_related(
            "order", "order__buyer", "order__listing__batch"
        ).prefetch_related("entries", "entries__actor")
        if not is_admin(self.request.user):
            queryset = queryset.filter(order__buyer=self.request.user)
        return queryset
