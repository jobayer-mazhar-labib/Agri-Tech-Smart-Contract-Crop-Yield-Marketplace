import uuid
from datetime import date, timedelta
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from crops import grading
from crops.models import CropBatch, CropPhoto, GradingResult

from .helpers import BaseAPITestCase, FakeGrader, make_image


class BatchTests(BaseAPITestCase):
    def test_agent_creates_batch(self):
        data = self.create_batch()
        self.assertEqual(data["crop_name"], "Tomato")  # normalised to Title Case
        self.assertEqual(data["grading_status"], "pending")
        self.assertIsNone(data["grade"])
        self.assertTrue(data["batch_code"].startswith("BAT-"))
        self.assertEqual(data["agent_id"], self.agent.id)

    def test_same_client_uuid_twice_creates_one_batch(self):
        payload = self.batch_payload()
        client = self.as_user(self.agent)
        first = client.post("/api/v1/batches/", payload, format="json")
        second = client.post("/api/v1/batches/", payload, format="json")
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.data["id"], second.data["id"])
        self.assertEqual(CropBatch.objects.count(), 1)

    def test_validation_errors(self):
        client = self.as_user(self.agent)
        cases = {
            "quantity_kg": self.batch_payload(quantity_kg="0"),
            "price_per_kg": self.batch_payload(price_per_kg="-5"),
            "harvest_date": self.batch_payload(harvest_date=(date.today() + timedelta(days=2)).isoformat()),
            "latitude": self.batch_payload(latitude="95.0"),
            "crop_name": self.batch_payload(crop_name=""),
            "client_uuid": self.batch_payload(client_uuid="not-a-uuid"),
        }
        for field, payload in cases.items():
            with self.subTest(field=field):
                response = client.post("/api/v1/batches/", payload, format="json")
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.data["error"]["code"], "validation_error")
                self.assertIn(field, response.data["error"]["details"])
        only_lat = self.batch_payload(longitude=None)
        self.assertEqual(client.post("/api/v1/batches/", only_lat, format="json").status_code, 400)
        self.assertEqual(CropBatch.objects.count(), 0)

    def test_gps_is_optional(self):
        data = self.create_batch(latitude=None, longitude=None)
        self.assertIsNone(data["latitude"])

    def test_agents_only_see_their_own_batches(self):
        mine = self.create_batch()
        self.create_batch(agent=self.agent2)
        listing = self.as_user(self.agent).get("/api/v1/batches/")
        self.assertEqual([b["id"] for b in listing.data["results"]], [mine["id"]])
        other = self.as_user(self.agent2).get(f"/api/v1/batches/{mine['id']}/")
        self.assertEqual(other.status_code, 404)
        self.assertEqual(self.as_user(self.admin).get("/api/v1/batches/").data["count"], 2)

    def test_buyers_cannot_use_batch_endpoints(self):
        self.assertEqual(self.as_user(self.buyer).get("/api/v1/batches/").status_code, 403)
        self.assertEqual(self.as_user(self.buyer).post("/api/v1/batches/", self.batch_payload(), format="json").status_code, 403)

    def test_update_and_delete_until_listed(self):
        batch = self.create_batch()
        client = self.as_user(self.agent)
        patched = client.patch(f"/api/v1/batches/{batch['id']}/", {"quantity_kg": "450"}, format="json")
        self.assertEqual(patched.status_code, 200)
        self.assertEqual(patched.data["quantity_kg"], "450.00")
        changed = client.patch(f"/api/v1/batches/{batch['id']}/", {"client_uuid": str(uuid.uuid4())}, format="json")
        self.assertEqual(changed.status_code, 400)
        self.assertEqual(client.delete(f"/api/v1/batches/{batch['id']}/").status_code, 204)

        listing = self.make_listing()
        locked = client.patch(f"/api/v1/batches/{listing['batch_id']}/", {"quantity_kg": "1"}, format="json")
        self.assertEqual(locked.status_code, 409)
        self.assertEqual(locked.data["error"]["code"], "batch_locked")
        self.assertEqual(client.delete(f"/api/v1/batches/{listing['batch_id']}/").status_code, 409)

    def test_updated_since_filter(self):
        self.create_batch()
        future = (date.today() + timedelta(days=1)).isoformat() + "T00:00:00Z"
        self.assertEqual(self.as_user(self.agent).get(f"/api/v1/batches/?updated_since={future}").data["count"], 0)


class PhotoTests(BaseAPITestCase):
    def test_upload_photo_and_retry_is_idempotent(self):
        batch = self.create_batch()
        photo_uuid = str(uuid.uuid4())
        first = self.upload_photo(batch["id"], client_uuid=photo_uuid)
        second = self.upload_photo(batch["id"], client_uuid=photo_uuid)
        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(len(second.data["photos"]), 1)
        self.assertTrue(second.data["photos"][0]["image_url"].startswith("http://testserver/media/batches/"))
        self.assertEqual(CropPhoto.objects.count(), 1)

    def test_rejects_non_images_and_unsupported_formats(self):
        batch = self.create_batch()
        text = SimpleUploadedFile("leaf.jpg", b"this is not an image", content_type="image/jpeg")
        corrupted = SimpleUploadedFile("leaf.jpg", make_image().read()[:200], content_type="image/jpeg")
        cases = {
            "text file": text,
            "corrupted jpeg": corrupted,
            "gif": make_image("GIF", name="leaf.gif"),
            "bmp": make_image("BMP", name="leaf.bmp"),
            "tiny": make_image(size=(20, 20)),
        }
        for label, image in cases.items():
            with self.subTest(label):
                response = self.upload_photo(batch["id"], image=image)
                self.assertEqual(response.status_code, 400)
                self.assertIn("image", response.data["error"]["details"])
        self.assertEqual(CropPhoto.objects.count(), 0)

    @override_settings(MAX_PHOTO_BYTES=1000)
    def test_rejects_oversized_file(self):
        batch = self.create_batch()
        response = self.upload_photo(batch["id"], image=make_image(size=(1200, 1200)))
        self.assertEqual(response.status_code, 400)

    @override_settings(MAX_PHOTOS_PER_BATCH=2)
    def test_photo_limit(self):
        batch = self.create_batch()
        self.assertEqual(self.upload_photo(batch["id"]).status_code, 201)
        self.assertEqual(self.upload_photo(batch["id"]).status_code, 201)
        third = self.upload_photo(batch["id"])
        self.assertEqual(third.status_code, 409)
        self.assertEqual(third.data["error"]["code"], "photo_limit_reached")

    def test_png_and_webp_accepted_and_other_agent_blocked(self):
        batch = self.create_batch()
        self.assertEqual(self.upload_photo(batch["id"], image=make_image("PNG", name="a.png")).status_code, 201)
        self.assertEqual(self.upload_photo(batch["id"], image=make_image("WEBP", name="a.webp")).status_code, 201)
        self.assertEqual(self.upload_photo(batch["id"], agent=self.agent2).status_code, 404)

    def test_delete_photo(self):
        batch = self.create_batch()
        photo_id = self.upload_photo(batch["id"]).data["photos"][0]["id"]
        client = self.as_user(self.agent)
        self.assertEqual(client.delete(f"/api/v1/batches/{batch['id']}/photos/{photo_id}/").status_code, 204)
        self.assertEqual(client.delete(f"/api/v1/batches/{batch['id']}/photos/{photo_id}/").status_code, 204)
        self.assertEqual(CropPhoto.objects.count(), 0)


class GradingTests(BaseAPITestCase):
    def test_ai_disabled_keeps_batch_pending(self):
        batch = self.create_batch()
        response = self.upload_photo(batch["id"])
        self.assertEqual(response.data["grading_status"], "pending")
        self.assertEqual(GradingResult.objects.count(), 0)

    def test_successful_grading_saved_on_batch(self):
        batch = self.create_batch()
        with mock.patch("crops.grading.get_grader", return_value=FakeGrader("A", 0.93)):
            response = self.upload_photo(batch["id"])
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["grade"], "A")
        self.assertAlmostEqual(response.data["grade_confidence"], 0.93)
        self.assertEqual(response.data["grading_status"], "graded")
        result = response.data["gradings"][0]
        self.assertEqual((result["source"], result["model_version"]), ("model", "test-fake-0"))

    def test_worst_grade_wins_across_photos(self):
        batch = self.create_batch()
        with mock.patch("crops.grading.get_grader", return_value=FakeGrader("A", 0.95)):
            self.upload_photo(batch["id"])
        with mock.patch("crops.grading.get_grader", return_value=FakeGrader("B", 0.71, "Tomato___Early_blight")):
            response = self.upload_photo(batch["id"])
        self.assertEqual(response.data["grade"], "B")
        self.assertAlmostEqual(response.data["grade_confidence"], 0.71)

    def test_model_crash_does_not_lose_photo_or_batch(self):
        batch = self.create_batch()
        with mock.patch("crops.grading.get_grader", return_value=FakeGrader(fail=True)):
            response = self.upload_photo(batch["id"])
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["grading_status"], "failed")
        self.assertEqual(len(response.data["photos"]), 1)
        self.assertIn("model crashed", response.data["gradings"][0]["error_message"])

    def test_missing_model_file_is_a_failed_grading_not_a_500(self):
        batch = self.create_batch()
        with mock.patch("crops.grading.get_grader", side_effect=grading.GraderUnavailable("model file missing")):
            response = self.upload_photo(batch["id"])
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["grading_status"], "failed")

    def test_invalid_model_output_is_rejected(self):
        batch = self.create_batch()
        for bad in (FakeGrader("EXCELLENT", 0.9), FakeGrader("A", 1.7)):
            with mock.patch("crops.grading.get_grader", return_value=bad):
                response = self.upload_photo(batch["id"])
            self.assertEqual(response.data["grading_status"], "failed")
            self.assertIsNone(response.data["grade"])

    def test_retry_grading_after_failure(self):
        batch = self.create_batch()
        with mock.patch("crops.grading.get_grader", return_value=FakeGrader(fail=True)):
            self.upload_photo(batch["id"])
        good = FakeGrader("B", 0.8)
        with mock.patch("crops.grading.get_grader", return_value=good):
            client = self.as_user(self.agent)
            first = client.post(f"/api/v1/batches/{batch['id']}/grade/")
            client.post(f"/api/v1/batches/{batch['id']}/grade/")
        self.assertEqual(first.data["grade"], "B")
        self.assertEqual(good.calls, 1)  # already-graded photos are not graded again

    def test_grade_endpoint_when_ai_disabled(self):
        batch = self.create_batch()
        self.upload_photo(batch["id"])
        response = self.as_user(self.agent).post(f"/api/v1/batches/{batch['id']}/grade/")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["error"]["code"], "ai_disabled")

    def test_manual_grade_is_admin_only_and_labelled(self):
        batch = self.create_batch()
        url = f"/api/v1/batches/{batch['id']}/manual-grade/"
        self.assertEqual(self.as_user(self.agent).post(url, {"grade": "A"}, format="json").status_code, 403)
        self.assertEqual(self.as_user(self.admin).post(url, {"grade": "Z"}, format="json").status_code, 400)
        response = self.as_user(self.admin).post(url, {"grade": "B", "note": "Inspected by hand"}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["grade"], "B")
        self.assertIsNone(response.data["grade_confidence"])
        self.assertEqual(response.data["gradings"][0]["source"], "manual")
        self.assertEqual(response.data["gradings"][0]["note"], "Inspected by hand")

    @override_settings(AUTO_PUBLISH_ELIGIBLE_BATCHES=True)
    def test_auto_publish_when_enabled(self):
        batch = self.create_batch()
        with mock.patch("crops.grading.get_grader", return_value=FakeGrader("A", 0.9)):
            response = self.upload_photo(batch["id"])
        self.assertEqual(response.data["listing_status"], "active")
