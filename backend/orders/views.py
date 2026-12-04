from decimal import Decimal

from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from common.permissions import IsAdminRole, IsBuyer, IsBuyerOrAdmin, is_admin

from . import services
from .models import Order


class OrderSerializer(serializers.ModelSerializer):
    listing_id = serializers.UUIDField(read_only=True)
    batch_id = serializers.UUIDField(source="listing.batch_id", read_only=True)
    batch_code = serializers.CharField(source="listing.batch.batch_code", read_only=True)
    crop_name = serializers.CharField(source="listing.batch.crop_name", read_only=True)
    region = serializers.CharField(source="listing.batch.region", read_only=True)
    grade = serializers.CharField(source="listing.batch.grade", read_only=True)
    buyer_id = serializers.IntegerField(read_only=True)
    buyer_name = serializers.CharField(source="buyer.display_name", read_only=True)
    escrow_id = serializers.UUIDField(source="escrow.id", read_only=True)
    escrow_state = serializers.CharField(source="escrow.state", read_only=True)

    class Meta:
        model = Order
        fields = [
            "id", "order_code", "status", "listing_id", "batch_id", "batch_code", "crop_name", "region", "grade",
            "buyer_id", "buyer_name", "quantity_kg", "unit_price", "total_amount",
            "delivery_address", "note", "escrow_id", "escrow_state",
            "placed_at", "delivered_at", "completed_at", "cancelled_at", "updated_at",
        ]
        read_only_fields = fields


class OrderCreateSerializer(serializers.Serializer):
    listing_id = serializers.UUIDField()
    quantity_kg = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=Decimal("0.01"))
    delivery_address = serializers.CharField(max_length=255)
    note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    idempotency_key = serializers.UUIDField(required=False, allow_null=True, default=None)

    def validate_delivery_address(self, value):
        value = value.strip()
        if len(value) < 5:
            raise serializers.ValidationError("Please enter a full delivery address.")
        return value


@extend_schema(tags=["orders"])
class OrderViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Bulk orders. Buyers see their own; administrators see all."""

    serializer_class = OrderSerializer
    filterset_fields = ["status"]
    search_fields = ["order_code", "listing__batch__crop_name"]
    ordering_fields = ["placed_at", "total_amount"]
    ordering = ["-placed_at"]

    def get_permissions(self):
        if self.action == "create":
            return [IsBuyer()]
        if self.action == "mark_delivered":
            return [IsAdminRole()]
        return [IsBuyerOrAdmin()]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Order.objects.none()  # only while generating API docs
        if getattr(self, "swagger_fake_view", False):
            return Order.objects.none()  # schema generation only
        queryset = Order.objects.select_related("buyer", "listing", "listing__batch", "escrow")
        if not is_admin(self.request.user):
            queryset = queryset.filter(buyer=self.request.user)
        return queryset

    def _respond(self, order, http_status=status.HTTP_200_OK):
        return Response(self.get_serializer(self.get_queryset().get(pk=order.pk)).data, status=http_status)

    @extend_schema(
        request=OrderCreateSerializer,
        responses={201: OrderSerializer, 200: OpenApiResponse(OrderSerializer, description="Same idempotency_key was already used; existing order returned.")},
    )
    def create(self, request):
        body = OrderCreateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        key = body.validated_data["idempotency_key"]
        already = bool(key) and Order.objects.filter(buyer=request.user, idempotency_key=key).exists()
        order = services.place_order(buyer=request.user, **body.validated_data)
        return self._respond(order, status.HTTP_200_OK if already else status.HTTP_201_CREATED)

    @extend_schema(request=None, responses=OrderSerializer)
    @action(detail=True, methods=["post"], url_path="mark-delivered")
    def mark_delivered(self, request, pk=None):
        """Administrator records that the goods were delivered."""
        return self._respond(services.mark_delivered(self.get_object(), request.user))

    @extend_schema(request=None, responses=OrderSerializer)
    @action(detail=True, methods=["post"], url_path="confirm-delivery")
    def confirm_delivery(self, request, pk=None):
        """Buyer confirms receipt; the simulated escrow is released."""
        order = self.get_object()
        if order.buyer_id != request.user.id:
            raise PermissionDenied("Only the buyer who placed the order can confirm delivery.")
        return self._respond(services.confirm_delivery(order, request.user))

    @extend_schema(request=None, responses=OrderSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        """Allowed only while the order is still `placed` (not yet delivered)."""
        return self._respond(services.cancel_order(self.get_object(), request.user))
