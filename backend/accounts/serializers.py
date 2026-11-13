from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import AgentProfile, User


class AgentProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = AgentProfile
        fields = ["region", "approval_status", "review_note", "reviewed_at"]
        read_only_fields = fields


class UserSerializer(serializers.ModelSerializer):
    agent_profile = AgentProfileSerializer(read_only=True)

    class Meta:
        model = User
        fields = [
            "id", "username", "email", "full_name", "phone", "organization",
            "role", "agent_profile", "date_joined",
        ]
        read_only_fields = ["id", "username", "role", "agent_profile", "date_joined"]


class RegisterSerializer(serializers.ModelSerializer):
    """Self-registration. Buyers can use the system at once; agents start as
    `pending` and cannot register batches until an administrator approves them.
    Administrators are never created through the API."""

    password = serializers.CharField(write_only=True, min_length=8, style={"input_type": "password"})
    role = serializers.ChoiceField(choices=[User.Role.BUYER, User.Role.AGENT])
    region = serializers.CharField(max_length=100, required=False, allow_blank=True, write_only=True)
    email = serializers.EmailField(required=False, allow_blank=True)

    class Meta:
        model = User
        fields = ["username", "password", "email", "full_name", "phone", "organization", "role", "region"]

    def validate(self, attrs):
        if attrs["role"] == User.Role.AGENT and not attrs.get("region", "").strip():
            raise serializers.ValidationError({"region": "Region is required for field agents."})
        candidate = User(
            username=attrs.get("username", ""), email=attrs.get("email", ""),
            full_name=attrs.get("full_name", ""),
        )
        try:
            validate_password(attrs["password"], user=candidate)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)})
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        region = validated_data.pop("region", "").strip()
        password = validated_data.pop("password")
        user = User(**validated_data)
        user.set_password(password)  # stored as a salted hash, never plain text
        user.save()
        if user.role == User.Role.AGENT:
            AgentProfile.objects.create(user=user, region=region)
        return user


class LoginSerializer(TokenObtainPairSerializer):
    """Standard JWT login that also returns the user, so clients do not need
    a second request to learn the role."""

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["role"] = user.role
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        data["user"] = UserSerializer(self.user).data
        return data


class LoginResponseSerializer(serializers.Serializer):
    """Only for the generated API documentation."""

    access = serializers.CharField()
    refresh = serializers.CharField()
    user = UserSerializer()


class AgentSerializer(serializers.ModelSerializer):
    """An agent as seen by administrators. `id` is the user ID."""

    region = serializers.CharField(source="agent_profile.region")
    approval_status = serializers.CharField(source="agent_profile.approval_status")
    review_note = serializers.CharField(source="agent_profile.review_note")
    reviewed_at = serializers.DateTimeField(source="agent_profile.reviewed_at")
    batch_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = User
        fields = [
            "id", "username", "email", "full_name", "phone", "region",
            "approval_status", "review_note", "reviewed_at", "batch_count", "date_joined",
        ]
        read_only_fields = fields


class AgentReviewSerializer(serializers.Serializer):
    note = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
