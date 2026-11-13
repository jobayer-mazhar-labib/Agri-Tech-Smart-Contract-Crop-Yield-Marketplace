import uuid
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from crops.models import CropBatch


class Listing(models.Model):
    """A batch offered to buyers. Price and stock are copied from the batch
    at publish time; `available_quantity_kg` then goes down as orders arrive."""

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        SOLD_OUT = "sold_out", "Sold out"
        WITHDRAWN = "withdrawn", "Withdrawn"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    batch = models.OneToOneField(CropBatch, on_delete=models.PROTECT, related_name="listing")
    price_per_kg = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    available_quantity_kg = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    published_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-published_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(available_quantity_kg__gte=0), name="listing_stock_not_negative"
            ),
        ]
        indexes = [models.Index(fields=["status", "price_per_kg"])]

    def __str__(self):
        return f"{self.batch.crop_name} {self.available_quantity_kg}kg @ {self.price_per_kg}"
