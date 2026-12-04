import hashlib
import json
from datetime import timezone as dt_timezone

from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.utils import timezone

from .models import GENESIS_HASH, AuditChainHead, AuditLog


def canonical_bytes(*, sequence, timestamp, actor_id, action, entity_type, entity_id, payload, prev_hash) -> bytes:
    """The exact bytes that get hashed.

    Canonical form = JSON with keys sorted alphabetically, no extra spaces,
    ASCII only, and the timestamp as a UTC ISO-8601 string with microseconds.
    The same record therefore always produces the same bytes, on any machine.
    """
    document = {
        "action": action,
        "actor_id": actor_id,
        "entity_id": str(entity_id),
        "entity_type": entity_type,
        "payload": payload,
        "prev_hash": prev_hash,
        "sequence": sequence,
        "timestamp": timestamp.astimezone(dt_timezone.utc).isoformat(timespec="microseconds"),
    }
    return json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def compute_hash(**fields) -> str:
    return hashlib.sha256(canonical_bytes(**fields)).hexdigest()


def _json_safe(payload) -> dict:
    """Turn Decimals, UUIDs and dates into strings so the payload reads back
    from the database exactly as it was hashed."""
    return json.loads(json.dumps(payload or {}, cls=DjangoJSONEncoder))


@transaction.atomic
def record_event(action: str, entity_type: str, entity_id, payload=None, actor=None) -> AuditLog:
    """Append one record to the chain. Runs inside the caller's transaction,
    so a business change and its audit record are saved (or rolled back) together."""
    AuditChainHead.objects.get_or_create(pk=1)
    head = AuditChainHead.objects.select_for_update().get(pk=1)

    fields = dict(
        sequence=head.last_sequence + 1,
        timestamp=timezone.now(),
        actor_id=getattr(actor, "id", None),
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        payload=_json_safe(payload),
        prev_hash=head.last_hash,
    )
    entry = AuditLog.objects.create(
        **fields, actor_username=getattr(actor, "username", "") or "", hash=compute_hash(**fields)
    )
    head.last_sequence = entry.sequence
    head.last_hash = entry.hash
    head.save(update_fields=["last_sequence", "last_hash"])
    return entry


def verify_chain() -> dict:
    """Recompute every hash from the first record. Returns where it breaks, if it does."""
    expected_prev = GENESIS_HASH
    expected_sequence = 1
    checked = 0
    for entry in AuditLog.objects.order_by("sequence").iterator():
        problem = None
        if entry.sequence != expected_sequence:
            problem = "sequence_gap"
        elif entry.prev_hash != expected_prev:
            problem = "broken_link"
        elif entry.hash != compute_hash(
            sequence=entry.sequence, timestamp=entry.timestamp, actor_id=entry.actor_id,
            action=entry.action, entity_type=entry.entity_type, entity_id=entry.entity_id,
            payload=entry.payload, prev_hash=entry.prev_hash,
        ):
            problem = "hash_mismatch"
        if problem:
            return {"valid": False, "checked": checked, "first_invalid_sequence": entry.sequence, "problem": problem}
        expected_prev = entry.hash
        expected_sequence += 1
        checked += 1

    head = AuditChainHead.objects.filter(pk=1).first()
    if head and (head.last_sequence != checked or head.last_hash != expected_prev):
        # Records were removed from the end of the chain.
        return {"valid": False, "checked": checked, "first_invalid_sequence": checked + 1, "problem": "truncated"}
    return {"valid": True, "checked": checked, "first_invalid_sequence": None, "problem": None}
