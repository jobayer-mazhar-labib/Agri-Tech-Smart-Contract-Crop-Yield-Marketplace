"""Role-based permission classes shared by every app."""
from rest_framework.permissions import BasePermission


def _role(request):
    user = request.user
    return getattr(user, "role", None) if user and user.is_authenticated else None


class IsAdminRole(BasePermission):
    message = "Administrator access is required."

    def has_permission(self, request, view):
        return _role(request) == "admin"


class IsBuyer(BasePermission):
    message = "Buyer access is required."

    def has_permission(self, request, view):
        return _role(request) == "buyer"


class IsAgent(BasePermission):
    message = "Field-agent access is required."

    def has_permission(self, request, view):
        return _role(request) == "agent"


class IsAgentOrAdmin(BasePermission):
    message = "Field-agent or administrator access is required."

    def has_permission(self, request, view):
        return _role(request) in ("agent", "admin")


class IsBuyerOrAdmin(BasePermission):
    message = "Buyer or administrator access is required."

    def has_permission(self, request, view):
        return _role(request) in ("buyer", "admin")


def is_admin(user) -> bool:
    return getattr(user, "role", None) == "admin"
