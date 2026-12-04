"""
SIMULATED escrow ledger.

No real money exists anywhere in this system. An EscrowAccount is a record
that says "the buyer's payment for this order is being held"; EscrowEntry
rows are the append-only ledger of everything that happened to it.
"""
import uuid

from django.conf import settings
from django.db import models


class EscrowAccount(models.Model):
    class State(models.TextChoices):
        CREATED = "created", "Created"
        AWAITING_DELIVERY = "awaiting_delivery", "Funds held - awaiting delivery"
        DELIVERED = "delivered", "Delivered - awaiting buyer confirmation"
        BUYER_CONFIRMED = "buyer_confirmed", "Buyer confirmed"
        RELEASED = "released", "Funds released to seller"
        CANCELLED = "cancelled", "Cancelled - funds returned to buyer"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.OneToOneField("orders.Order", on_delete=models.PROTECT, related_name="escrow")
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3, default="BDT")
    state = models.CharField(max_length=17, choices=State.choices, default=State.CREATED, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    # States in which the simulated funds are sitting in escrow.
    HOLDING_STATES = (State.AWAITING_DELIVERY, State.DELIVERED, State.BUYER_CONFIRMED)

    @property
    def held_amount(self):
        return self.amount if self.state in self.HOLDING_STATES else 0

    def __str__(self):
        return f"Escrow {self.order.order_code} {self.amount} {self.currency} [{self.state}]"


class ImmutableQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise PermissionError("Ledger entries are append-only and cannot be updated.")

    def delete(self):
        raise PermissionError("Ledger entries are append-only and cannot be deleted.")


class EscrowEntry(models.Model):
    """One line of the ledger. Never edited or deleted after it is written."""

    class EntryType(models.TextChoices):
        OPEN = "open", "Escrow opened"
        HOLD = "hold", "Simulated payment placed in escrow"
        DELIVERY = "delivery", "Delivery recorded"
        CONFIRMATION = "confirmation", "Buyer confirmed delivery"
        RELEASE = "release", "Simulated funds released to seller"
        REFUND = "refund", "Simulated funds returned to buyer"

    escrow = models.ForeignKey(EscrowAccount, on_delete=models.PROTECT, related_name="entries")
    entry_type = models.CharField(max_length=12, choices=EntryType.choices)
    from_state = models.CharField(max_length=17, blank=True)
    to_state = models.CharField(max_length=17)
    amount = models.DecimalField(max_digits=14, decimal_places=2, default=0, help_text="Simulated amount moved by this entry.")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    note = models.CharField(max_length=255, blank=True)
    audit_sequence = models.PositiveBigIntegerField(help_text="Matching record in the hash-chained audit trail.")
    created_at = models.DateTimeField(auto_now_add=True)

    objects = ImmutableQuerySet.as_manager()

    class Meta:
        ordering = ["id"]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionError("Ledger entries are append-only and cannot be modified.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("Ledger entries are append-only and cannot be deleted.")
