from django.contrib import admin

from .models import CropBatch, CropPhoto, GradingResult


class CropPhotoInline(admin.TabularInline):
    model = CropPhoto
    extra = 0
    readonly_fields = ("client_uuid", "image", "captured_at", "created_at")


@admin.register(CropBatch)
class CropBatchAdmin(admin.ModelAdmin):
    list_display = ("batch_code", "crop_name", "agent", "quantity_kg", "price_per_kg", "grade", "grading_status")
    list_filter = ("grade", "grading_status", "region")
    search_fields = ("batch_code", "crop_name")
    readonly_fields = ("id", "client_uuid", "batch_code", "grade", "grade_confidence", "grading_status")
    inlines = [CropPhotoInline]


@admin.register(GradingResult)
class GradingResultAdmin(admin.ModelAdmin):
    list_display = ("batch", "source", "status", "grade", "confidence", "model_version", "created_at")
    list_filter = ("source", "status", "grade")
