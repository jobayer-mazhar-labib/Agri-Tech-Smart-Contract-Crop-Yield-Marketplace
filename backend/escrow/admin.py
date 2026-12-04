from django.contrib import admin

from .models import EscrowAccount, EscrowEntry


class ReadOnlyAdmin(admin.ModelAdmin):
    """The ledger can be inspected in the admin site but never edited there."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(EscrowAccount)
class EscrowAccountAdmin(ReadOnlyAdmin):
    list_display = ("order", "amount", "currency", "state", "updated_at")
    list_filter = ("state",)


@admin.register(EscrowEntry)
class EscrowEntryAdmin(ReadOnlyAdmin):
    list_display = ("escrow", "entry_type", "from_state", "to_state", "amount", "created_at")
    list_filter = ("entry_type",)
