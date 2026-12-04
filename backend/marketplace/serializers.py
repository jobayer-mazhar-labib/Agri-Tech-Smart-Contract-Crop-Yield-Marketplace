from rest_framework import serializers

from crops.serializers import CropPhotoSerializer

from .models import Listing


class ListingSerializer(serializers.ModelSerializer):
    """A flat view of listing + batch, so clients do not have to dig through
    nested objects to show a marketplace card."""

    batch_id = serializers.UUIDField(read_only=True)
    batch_code = serializers.CharField(source="batch.batch_code")
    crop_name = serializers.CharField(source="batch.crop_name")
    region = serializers.CharField(source="batch.region")
    harvest_date = serializers.DateField(source="batch.harvest_date")
    grade = serializers.CharField(source="batch.grade")
    grade_confidence = serializers.FloatField(source="batch.grade_confidence", allow_null=True)
    grade_source = serializers.SerializerMethodField()
    latitude = serializers.DecimalField(source="batch.latitude", max_digits=9, decimal_places=6, allow_null=True)
    longitude = serializers.DecimalField(source="batch.longitude", max_digits=9, decimal_places=6, allow_null=True)
    total_quantity_kg = serializers.DecimalField(source="batch.quantity_kg", max_digits=10, decimal_places=2)
    agent_name = serializers.CharField(source="batch.agent.display_name")
    notes = serializers.CharField(source="batch.notes")
    photos = CropPhotoSerializer(source="batch.photos", many=True)

    class Meta:
        model = Listing
        fields = [
            "id", "status", "batch_id", "batch_code", "crop_name", "region", "harvest_date",
            "grade", "grade_confidence", "grade_source", "price_per_kg", "available_quantity_kg",
            "total_quantity_kg", "latitude", "longitude", "agent_name", "notes", "photos", "published_at",
        ]
        read_only_fields = fields

    def get_grade_source(self, listing) -> str:
        """"manual" when an administrator set the grade, otherwise "model"."""
        gradings = listing.batch.gradings.all()  # prefetched, newest first
        return "manual" if any(g.source == "manual" for g in gradings) else "model"


class MarketplaceFacetsSerializer(serializers.Serializer):
    crops = serializers.ListField(child=serializers.CharField())
    regions = serializers.ListField(child=serializers.CharField())
    grades = serializers.ListField(child=serializers.CharField())
    min_price = serializers.DecimalField(max_digits=10, decimal_places=2, allow_null=True)
    max_price = serializers.DecimalField(max_digits=10, decimal_places=2, allow_null=True)
