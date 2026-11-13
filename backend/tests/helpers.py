import io
import shutil
import tempfile
import uuid
from datetime import date

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework.test import APIClient, APITestCase

from accounts.models import AgentProfile, User

PASSWORD = "Str0ng-Test-Pass!"


def make_image(fmt="JPEG", size=(256, 256), name="leaf.jpg", color=(40, 140, 60)) -> SimpleUploadedFile:
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, fmt)
    return SimpleUploadedFile(name, buffer.getvalue(), content_type=f"image/{fmt.lower()}")


class FakeGrader:
    """Stands in for the PyTorch model in tests. It is NOT a model and its
    numbers say nothing about real accuracy."""

    def __init__(self, grade="A", confidence=0.93, predicted_class="Tomato___healthy", fail=False):
        self.grade, self.confidence, self.predicted_class, self.fail = grade, confidence, predicted_class, fail
        self.calls = 0

    def predict_bytes(self, image_bytes):
        self.calls += 1
        if self.fail:
            raise RuntimeError("model crashed")
        return {
            "predicted_class": self.predicted_class, "grade": self.grade,
            "confidence": self.confidence, "model_version": "test-fake-0",
        }


class BaseAPITestCase(APITestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._media = tempfile.mkdtemp(prefix="agritech-test-media-")
        cls._override = override_settings(MEDIA_ROOT=cls._media, AI_GRADER_BACKEND="disabled")
        cls._override.enable()

    @classmethod
    def tearDownClass(cls):
        cls._override.disable()
        shutil.rmtree(cls._media, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.admin = User.objects.create_user("admin1", password=PASSWORD, role="admin", full_name="Admin One")
        self.buyer = User.objects.create_user("buyer1", password=PASSWORD, role="buyer", full_name="Buyer One")
        self.buyer2 = User.objects.create_user("buyer2", password=PASSWORD, role="buyer")
        self.agent = self.make_agent("agent1", "approved")
        self.agent2 = self.make_agent("agent2", "approved")

    def make_agent(self, username, status="pending", region="Bogura"):
        user = User.objects.create_user(username, password=PASSWORD, role="agent", full_name=username.title())
        AgentProfile.objects.create(user=user, region=region, approval_status=status)
        return user

    def as_user(self, user) -> APIClient:
        client = APIClient()
        client.force_authenticate(user)
        return client

    def batch_payload(self, **overrides) -> dict:
        payload = {
            "client_uuid": str(uuid.uuid4()), "crop_name": "tomato", "quantity_kg": "500.00",
            "price_per_kg": "42.50", "harvest_date": date.today().isoformat(),
            "latitude": "24.848100", "longitude": "89.373000", "region": "Bogura", "notes": "",
        }
        payload.update(overrides)
        return payload

    def create_batch(self, agent=None, **overrides) -> dict:
        response = self.as_user(agent or self.agent).post("/api/v1/batches/", self.batch_payload(**overrides), format="json")
        self.assertEqual(response.status_code, 201, response.data)
        return response.data

    def upload_photo(self, batch_id, agent=None, **overrides):
        body = {"image": make_image(), "client_uuid": str(uuid.uuid4())}
        body.update(overrides)
        return self.as_user(agent or self.agent).post(f"/api/v1/batches/{batch_id}/photos/", body, format="multipart")

    def make_listing(self, grade="A", **overrides) -> dict:
        """Batch + photo + manual grade + publish. Returns the listing JSON."""
        batch = self.create_batch(**overrides)
        self.assertEqual(self.upload_photo(batch["id"]).status_code, 201)
        admin = self.as_user(self.admin)
        graded = admin.post(f"/api/v1/batches/{batch['id']}/manual-grade/", {"grade": grade}, format="json")
        self.assertEqual(graded.status_code, 200, graded.data)
        published = admin.post(f"/api/v1/batches/{batch['id']}/publish/")
        self.assertEqual(published.status_code, 201, published.data)
        return published.data

    def place_order(self, listing_id, quantity="100.00", buyer=None, **extra):
        body = {"listing_id": listing_id, "quantity_kg": quantity, "delivery_address": "Kawran Bazar, Dhaka"}
        body.update(extra)
        return self.as_user(buyer or self.buyer).post("/api/v1/orders/", body, format="json")
