import uuid
from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


class Grade(models.TextChoices):
    A = "A", "Grade A"
    B = "B", "Grade B"
    DISCARD = "DISCARD", "Discard"


def generate_batch_code() -> str:
    """Human-readable batch ID, e.g. BAT-20261113-7F3A9C1B."""
    return f"BAT-{timezone.localdate():%Y%m%d}-{uuid.uuid4().hex[:8].upper()}"


class CropBatch(models.Model):
    """One harvested lot registered by a field agent."""

    class GradingStatus(models.TextChoices):
        PENDING = "pending", "Not graded yet"
        GRADED = "graded", "Graded"
        FAILED = "failed", "Grading failed"

    # `id` is the SERVER id. `client_uuid` is the id the phone generated while
    # offline; (agent, client_uuid) is unique, which makes re-sending the same
    # batch after a dropped connection harmless.
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client_uuid = models.UUIDField()
    batch_code = models.CharField(max_length=24, unique=True, default=generate_batch_code, editable=False)
    agent = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="batches")

    crop_name = models.CharField(max_length=80, db_index=True)
    quantity_kg = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    price_per_kg = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    harvest_date = models.DateField(db_index=True)
    latitude = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True,
        validators=[MinValueValidator(Decimal("-90")), MaxValueValidator(Decimal("90"))],
    )
    longitude = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True,
        validators=[MinValueValidator(Decimal("-180")), MaxValueValidator(Decimal("180"))],
    )
    region = models.CharField(max_length=100, db_index=True)
    notes = models.CharField(max_length=500, blank=True)

    grade = models.CharField(max_length=7, choices=Grade.choices, null=True, blank=True, db_index=True)
    grade_confidence = models.FloatField(
        null=True, blank=True, validators=[MinValueValidator(0.0), MaxValueValidator(1.0)]
    )
    grading_status = models.CharField(
        max_length=8, choices=GradingStatus.choices, default=GradingStatus.PENDING, db_index=True
    )

    recorded_at = models.DateTimeField(null=True, blank=True, help_text="When the agent saved it on the phone.")
    created_at = models.DateTimeField(auto_now_add=True, help_text="When the server first received it.")
    updated_at = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["agent", "client_uuid"], name="uniq_batch_per_agent_client_uuid"),
            models.CheckConstraint(condition=models.Q(quantity_kg__gt=0), name="batch_quantity_positive"),
            models.CheckConstraint(condition=models.Q(price_per_kg__gt=0), name="batch_price_positive"),
        ]

    @property
    def is_listed(self) -> bool:
        return hasattr(self, "listing")

    def __str__(self):
        return f"{self.batch_code} {self.crop_name} {self.quantity_kg}kg"


def photo_upload_path(instance, filename: str) -> str:
    # The original filename is never used: it could contain anything.
    extension = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}.get(getattr(instance, "_image_format", ""), "jpg")
    return f"batches/{instance.batch_id}/{uuid.uuid4().hex}.{extension}"


class CropPhoto(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    batch = models.ForeignKey(CropBatch, on_delete=models.CASCADE, related_name="photos")
    client_uuid = models.UUIDField()
    image = models.ImageField(upload_to=photo_upload_path, max_length=255)
    captured_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(fields=["batch", "client_uuid"], name="uniq_photo_per_batch_client_uuid"),
        ]


class GradingResult(models.Model):
    """One grading attempt. Kept as history: the batch's current grade is
    derived from these rows in crops/grading.py."""

    class Source(models.TextChoices):
        MODEL = "model", "AI model"
        MANUAL = "manual", "Manual (administrator)"

    class Status(models.TextChoices):
        SUCCESS = "success", "Success"
        FAILED = "failed", "Failed"

    batch = models.ForeignKey(CropBatch, on_delete=models.CASCADE, related_name="gradings")
    photo = models.ForeignKey(CropPhoto, null=True, blank=True, on_delete=models.CASCADE, related_name="gradings")
    source = models.CharField(max_length=6, choices=Source.choices)
    status = models.CharField(max_length=7, choices=Status.choices)
    predicted_class = models.CharField(max_length=100, blank=True)
    grade = models.CharField(max_length=7, choices=Grade.choices, null=True, blank=True)
    confidence = models.FloatField(null=True, blank=True)
    model_version = models.CharField(max_length=64, blank=True)
    error_message = models.CharField(max_length=255, blank=True)
    graded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
