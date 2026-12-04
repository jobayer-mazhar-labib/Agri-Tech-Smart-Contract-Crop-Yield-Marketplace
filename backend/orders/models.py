import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from marketplace.models import Listing


def generate_order_code() -> str:
    return f"ORD-{timezone.localdate():%Y%m%d}-{uuid.uuid4().hex[:8].upper()}"


class Order(models.Model):
    """A bulk order for part (or all) of one listing."""

    class Status(models.TextChoices):
        PLACED = "placed", "Placed - awaiting delivery"
        DELIVERED = "delivered", "Delivered - awaiting buyer confirmation"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order_code = models.CharField(max_length=24, unique=True, default=generate_order_code, editable=False)
    buyer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="orders")
    listing = models.ForeignKey(Listing, on_delete=models.PROTECT, related_name="orders")
    quantity_kg = models.DecimalField(max_digits=10, decimal_places=2)
    # Price is copied at order time so later price changes never alter an order.
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    total_amount = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.PLACED, db_index=True)
    delivery_address = models.CharField(max_length=255)
    note = models.CharField(max_length=500, blank=True)
    # Optional key from the client: sending the same order twice (double click,
    # network retry) returns the first order instead of creating a second one.
    idempotency_key = models.UUIDField(null=True, blank=True)

    placed_at = models.DateTimeField(auto_now_add=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-placed_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["buyer", "idempotency_key"], name="uniq_order_idempotency_key",
                condition=models.Q(idempotency_key__isnull=False),
            ),
            models.CheckConstraint(condition=models.Q(quantity_kg__gt=0), name="order_quantity_positive"),
        ]

    def __str__(self):
        return f"{self.order_code} [{self.status}]"
