"""
All order state changes live here. Each function is one database transaction:
either the stock, the order, the escrow ledger and the audit trail all change,
or none of them do.
"""
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from audit.services import record_event
from common.exceptions import ConflictError
from escrow import services as escrow_services
from escrow.models import EscrowAccount
from marketplace.models import Listing

from .models import Order

CENT = Decimal("0.01")


def _locked(order: Order) -> Order:
    return Order.objects.select_for_update().get(pk=order.pk)


def _require_status(order: Order, expected: str, verb: str):
    if order.status != expected:
        raise ConflictError(f"Cannot {verb} an order whose status is '{order.status}'.", code="invalid_order_state")


@transaction.atomic
def place_order(*, buyer, listing_id, quantity_kg, delivery_address, note="", idempotency_key=None) -> Order:
    if idempotency_key:
        existing = Order.objects.filter(buyer=buyer, idempotency_key=idempotency_key).first()
        if existing:
            return existing

    # SELECT ... FOR UPDATE: a second buyer ordering the same listing waits
    # here until this transaction finishes, then sees the reduced stock.
    # That is what prevents overselling.
    listing = Listing.objects.select_for_update().filter(pk=listing_id).first()
    if listing is None:
        raise NotFound("Listing not found.")
    if listing.status != Listing.Status.ACTIVE:
        raise ConflictError("This listing is no longer available.", code="listing_unavailable")
    if quantity_kg > listing.available_quantity_kg:
        raise ValidationError(
            {"quantity_kg": f"Only {listing.available_quantity_kg} kg is available."}, code="insufficient_stock"
        )

    # The server computes the total. Whatever the browser calculated is ignored.
    total = (quantity_kg * listing.price_per_kg).quantize(CENT, rounding=ROUND_HALF_UP)

    listing.available_quantity_kg -= quantity_kg
    if listing.available_quantity_kg == 0:
        listing.status = Listing.Status.SOLD_OUT
    listing.save(update_fields=["available_quantity_kg", "status", "updated_at"])

    order = Order.objects.create(
        buyer=buyer, listing=listing, quantity_kg=quantity_kg, unit_price=listing.price_per_kg,
        total_amount=total, delivery_address=delivery_address, note=note, idempotency_key=idempotency_key,
    )
    record_event(
        "order.placed", "order", order.id,
        {"order_code": order.order_code, "listing_id": listing.id, "quantity_kg": quantity_kg,
         "unit_price": order.unit_price, "total_amount": total},
        actor=buyer,
    )
    escrow_services.open_escrow(order, actor=buyer)
    return order


@transaction.atomic
def mark_delivered(order: Order, actor) -> Order:
    order = _locked(order)
    _require_status(order, Order.Status.PLACED, "mark as delivered")
    order.status = Order.Status.DELIVERED
    order.delivered_at = timezone.now()
    order.save(update_fields=["status", "delivered_at", "updated_at"])
    record_event("order.delivered", "order", order.id, {"order_code": order.order_code}, actor=actor)
    escrow_services.transition(order.escrow, EscrowAccount.State.DELIVERED, actor, "Delivery recorded by administrator.")
    return order


@transaction.atomic
def confirm_delivery(order: Order, actor) -> Order:
    order = _locked(order)
    _require_status(order, Order.Status.DELIVERED, "confirm delivery of")
    order.status = Order.Status.COMPLETED
    order.completed_at = timezone.now()
    order.save(update_fields=["status", "completed_at", "updated_at"])
    record_event("order.completed", "order", order.id, {"order_code": order.order_code}, actor=actor)
    escrow_services.transition(order.escrow, EscrowAccount.State.BUYER_CONFIRMED, actor, "Buyer confirmed delivery.")
    escrow_services.transition(order.escrow, EscrowAccount.State.RELEASED, actor, "Simulated funds released to seller.")
    return order


@transaction.atomic
def cancel_order(order: Order, actor) -> Order:
    order = _locked(order)
    _require_status(order, Order.Status.PLACED, "cancel")

    # Put the reserved stock back.
    listing = Listing.objects.select_for_update().get(pk=order.listing_id)
    listing.available_quantity_kg += order.quantity_kg
    if listing.status == Listing.Status.SOLD_OUT:
        listing.status = Listing.Status.ACTIVE
    listing.save(update_fields=["available_quantity_kg", "status", "updated_at"])

    order.status = Order.Status.CANCELLED
    order.cancelled_at = timezone.now()
    order.save(update_fields=["status", "cancelled_at", "updated_at"])
    record_event(
        "order.cancelled", "order", order.id,
        {"order_code": order.order_code, "restored_quantity_kg": order.quantity_kg}, actor=actor,
    )
    escrow_services.transition(order.escrow, EscrowAccount.State.CANCELLED, actor, "Order cancelled; simulated funds returned to buyer.")
    return order
