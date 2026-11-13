"""
Hash-chained audit trail.

Each row stores the SHA-256 hash of its own content *plus the previous row's
hash*. Changing or deleting any old row breaks every hash after it, which
`audit.services.verify_chain()` detects. This is tamper-EVIDENCE inside one
database. It is not a blockchain: there is no distributed consensus.
"""
from django.db import models

GENESIS_HASH = "0" * 64


class ImmutableQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise PermissionError("Audit records are append-only and cannot be updated.")

    def delete(self):
        raise PermissionError("Audit records are append-only and cannot be deleted.")


class AuditLog(models.Model):
    sequence = models.PositiveBigIntegerField(unique=True)
    timestamp = models.DateTimeField()
    # Plain values instead of a foreign key, so deleting a user can never
    # rewrite history.
    actor_id = models.BigIntegerField(null=True, blank=True)
    actor_username = models.CharField(max_length=150, blank=True)
    action = models.CharField(max_length=64, db_index=True)
    entity_type = models.CharField(max_length=32)
    entity_id = models.CharField(max_length=64)
    payload = models.JSONField(default=dict)
    prev_hash = models.CharField(max_length=64)
    hash = models.CharField(max_length=64, unique=True)

    objects = ImmutableQuerySet.as_manager()

    class Meta:
        ordering = ["sequence"]
        indexes = [models.Index(fields=["entity_type", "entity_id"])]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionError("Audit records are append-only and cannot be modified.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("Audit records are append-only and cannot be deleted.")

    def __str__(self):
        return f"#{self.sequence} {self.action} {self.entity_type}:{self.entity_id}"


class AuditChainHead(models.Model):
    """Single-row table. Locking this row (SELECT ... FOR UPDATE) makes sure
    two simultaneous requests can never append with the same sequence number."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    last_sequence = models.PositiveBigIntegerField(default=0)
    last_hash = models.CharField(max_length=64, default=GENESIS_HASH)
