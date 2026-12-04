from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Every person in the system. `role` decides what they may do."""

    class Role(models.TextChoices):
        ADMIN = "admin", "Administrator"
        BUYER = "buyer", "Buyer"
        AGENT = "agent", "Field agent"

    role = models.CharField(max_length=10, choices=Role.choices, default=Role.BUYER, db_index=True)
    full_name = models.CharField(max_length=150, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    organization = models.CharField(max_length=150, blank=True)

    def save(self, *args, **kwargs):
        # `createsuperuser` accounts are always administrators.
        if self.is_superuser:
            self.role = self.Role.ADMIN
        super().save(*args, **kwargs)

    @property
    def display_name(self) -> str:
        return self.full_name or self.username

    def __str__(self):
        return f"{self.username} ({self.role})"


class AgentProfile(models.Model):
    """Extra data for field agents, including the admin approval workflow."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending approval"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        SUSPENDED = "suspended", "Suspended"

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="agent_profile")
    region = models.CharField(max_length=100)
    approval_status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    review_note = models.CharField(max_length=255, blank=True)
    reviewed_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name="reviewed_agents"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def is_approved(self) -> bool:
        return self.approval_status == self.Status.APPROVED

    def __str__(self):
        return f"{self.user.username} - {self.region} [{self.approval_status}]"
