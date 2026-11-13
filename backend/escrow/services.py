from decimal import Decimal

from django.conf import settings
from django.db import transaction

from audit.services import record_event
from common.exceptions import ConflictError

from .models import EscrowAccount, EscrowEntry

State = EscrowAccount.State
EntryType = EscrowEntry.EntryType

# The state machine. Anything not listed here is rejected.
ALLOWED_TRANSITIONS = {
    State.CREATED: {State.AWAITING_DELIVERY, State.CANCELLED},
    State.AWAITING_DELIVERY: {State.DELIVERED, State.CANCELLED},
    State.DELIVERED: {State.BUYER_CONFIRMED},
    State.BUYER_CONFIRMED: {State.RELEASED},
    State.RELEASED: set(),
    State.CANCELLED: set(),
}

# Which ledger entry a transition writes, and whether it moves the (simulated) money.
_ENTRY_FOR = {
    State.AWAITING_DELIVERY: (EntryType.HOLD, True),
    State.DELIVERED: (EntryType.DELIVERY, False),
    State.BUYER_CONFIRMED: (EntryType.CONFIRMATION, False),
    State.RELEASED: (EntryType.RELEASE, True),
    State.CANCELLED: (EntryType.REFUND, True),
}


def _write_entry(escrow, entry_type, from_state, to_state, amount, actor, note) -> EscrowEntry:
    audit = record_event(
        f"escrow.{entry_type}", "escrow", escrow.id,
        {"order_id": escrow.order_id, "from_state": from_state, "to_state": to_state,
         "amount": amount, "currency": escrow.currency, "simulated": True},
        actor=actor,
    )
    return EscrowEntry.objects.create(
        escrow=escrow, entry_type=entry_type, from_state=from_state, to_state=to_state,
        amount=amount, actor=actor, note=note, audit_sequence=audit.sequence,
    )


@transaction.atomic
def open_escrow(order, actor) -> EscrowAccount:
    """Create the escrow for a new order and immediately record the simulated
    payment, leaving it in `awaiting_delivery`."""
    escrow = EscrowAccount.objects.create(
        order=order, amount=order.total_amount, currency=settings.ESCROW_CURRENCY
    )
    _write_entry(escrow, EntryType.OPEN, "", State.CREATED, Decimal("0.00"), actor, "Escrow record created (simulation).")
    return transition(escrow, State.AWAITING_DELIVERY, actor, "Simulated payment received and held.")


@transaction.atomic
def transition(escrow: EscrowAccount, to_state: str, actor, note: str = "") -> EscrowAccount:
    # Lock the row so two requests cannot both move the same escrow.
    escrow = EscrowAccount.objects.select_for_update().get(pk=escrow.pk)
    if to_state not in ALLOWED_TRANSITIONS[escrow.state]:
        raise ConflictError(
            f"Escrow cannot move from '{escrow.state}' to '{to_state}'.", code="invalid_escrow_transition"
        )
    # A refund from `created` moves nothing, because nothing was held yet.
    entry_type, moves_money = _ENTRY_FOR[to_state]
    if to_state == State.CANCELLED and escrow.state == State.CREATED:
        moves_money = False
    from_state = escrow.state
    escrow.state = to_state
    escrow.save(update_fields=["state", "updated_at"])
    _write_entry(
        escrow, entry_type, from_state, to_state,
        escrow.amount if moves_money else Decimal("0.00"), actor, note,
    )
    return escrow
