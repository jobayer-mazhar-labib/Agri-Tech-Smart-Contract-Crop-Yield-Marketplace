from django.contrib import admin

from .models import Listing


@admin.register(Listing)
class ListingAdmin(admin.ModelAdmin):
    list_display = ("batch", "price_per_kg", "available_quantity_kg", "status", "published_at")
    list_filter = ("status",)
    readonly_fields = ("id", "batch", "published_by", "published_at")
