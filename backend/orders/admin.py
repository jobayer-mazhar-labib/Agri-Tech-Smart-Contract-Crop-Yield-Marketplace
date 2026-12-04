from django.contrib import admin

from .models import Order


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    """View only: order status must change through the API so that stock,
    escrow and the audit trail stay consistent."""

    list_display = ("order_code", "buyer", "listing", "quantity_kg", "total_amount", "status", "placed_at")
    list_filter = ("status",)
    search_fields = ("order_code",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
