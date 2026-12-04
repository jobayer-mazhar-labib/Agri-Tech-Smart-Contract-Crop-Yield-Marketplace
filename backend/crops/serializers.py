from django.conf import settings
from django.utils import timezone
from PIL import Image
from rest_framework import serializers

from .models import CropBatch, CropPhoto, Grade, GradingResult

ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
MIN_IMAGE_SIDE = 64
MAX_IMAGE_SIDE = 8000


class CropPhotoSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = CropPhoto
        fields = ["id", "client_uuid", "image_url", "captured_at", "created_at"]

    def get_image_url(self, photo) -> str:
        request = self.context.get("request")
        url = photo.image.url
        return request.build_absolute_uri(url) if request else url


class CropPhotoUploadSerializer(serializers.Serializer):
    """multipart/form-data body of POST /batches/{id}/photos/"""

    image = serializers.ImageField()
    client_uuid = serializers.UUIDField()
    captured_at = serializers.DateTimeField(required=False, allow_null=True)

    def validate_image(self, image):
        if image.size > settings.MAX_PHOTO_BYTES:
            limit_mb = settings.MAX_PHOTO_BYTES / (1024 * 1024)
            raise serializers.ValidationError(f"Image is too large. The limit is {limit_mb:.0f} MB.")
        # DRF's ImageField has already proved that Pillow can open the file.
        # Here we check the real format (not the filename) and the dimensions.
        image.seek(0)
        with Image.open(image) as opened:
            image_format, (width, height) = opened.format, opened.size
        image.seek(0)
        if image_format not in ALLOWED_IMAGE_FORMATS:
            raise serializers.ValidationError("Unsupported image format. Use JPEG, PNG or WEBP.")
        if min(width, height) < MIN_IMAGE_SIDE or max(width, height) > MAX_IMAGE_SIDE:
            raise serializers.ValidationError(
                f"Image must be between {MIN_IMAGE_SIDE} and {MAX_IMAGE_SIDE} pixels on each side."
            )
        image.detected_format = image_format
        return image


class GradingResultSerializer(serializers.ModelSerializer):
    photo_id = serializers.UUIDField(read_only=True, allow_null=True)
    note = serializers.SerializerMethodField()

    class Meta:
        model = GradingResult
        fields = [
            "id", "photo_id", "source", "status", "predicted_class", "grade",
            "confidence", "model_version", "error_message", "note", "created_at",
        ]

    def get_note(self, result) -> str:
        return result.error_message if result.source == GradingResult.Source.MANUAL else ""

    def to_representation(self, result):
        data = super().to_representation(result)
        if result.source == GradingResult.Source.MANUAL:
            data["error_message"] = ""  # for manual grades this column stores the admin's note
        return data


class CropBatchSerializer(serializers.ModelSerializer):
    client_uuid = serializers.UUIDField()
    agent_id = serializers.IntegerField(read_only=True)
    agent_name = serializers.CharField(source="agent.display_name", read_only=True)
    region = serializers.CharField(max_length=100, required=False, allow_blank=True)
    photos = CropPhotoSerializer(many=True, read_only=True)
    gradings = GradingResultSerializer(many=True, read_only=True)
    listing_id = serializers.SerializerMethodField()
    listing_status = serializers.SerializerMethodField()

    class Meta:
        model = CropBatch
        fields = [
            "id", "client_uuid", "batch_code", "agent_id", "agent_name",
            "crop_name", "quantity_kg", "price_per_kg", "harvest_date",
            "latitude", "longitude", "region", "notes",
            "grade", "grade_confidence", "grading_status",
            "photos", "gradings", "listing_id", "listing_status",
            "recorded_at", "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "batch_code", "grade", "grade_confidence", "grading_status", "created_at", "updated_at",
        ]
        validators = []  # (agent, client_uuid) uniqueness is handled as idempotency in the view

    def get_listing_id(self, batch) -> str | None:
        return str(batch.listing.id) if batch.is_listed else None

    def get_listing_status(self, batch) -> str | None:
        return batch.listing.status if batch.is_listed else None

    def validate_crop_name(self, value):
        value = " ".join(value.split()).title()
        if len(value) < 2:
            raise serializers.ValidationError("Crop name is too short.")
        return value

    def validate_harvest_date(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("Harvest date cannot be in the future.")
        return value

    def validate(self, attrs):
        if self.instance is not None and "client_uuid" in attrs and attrs["client_uuid"] != self.instance.client_uuid:
            raise serializers.ValidationError({"client_uuid": "client_uuid cannot be changed."})

        def current(name):
            return attrs[name] if name in attrs else getattr(self.instance, name, None)

        if (current("latitude") is None) != (current("longitude") is None):
            raise serializers.ValidationError(
                {"latitude": "Send latitude and longitude together, or neither."}
            )
        if "region" in attrs:
            attrs["region"] = " ".join(attrs["region"].split()).title()
        if self.instance is None and not attrs.get("region"):
            profile = getattr(self.context["request"].user, "agent_profile", None)
            attrs["region"] = profile.region if profile else ""
        if "region" in attrs and not attrs["region"]:
            raise serializers.ValidationError({"region": "Region is required."})
        return attrs


class ManualGradeSerializer(serializers.Serializer):
    grade = serializers.ChoiceField(choices=Grade.choices)
    note = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
