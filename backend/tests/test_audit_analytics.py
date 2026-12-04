from django.db import connection

from audit.models import GENESIS_HASH, AuditLog
from audit.services import compute_hash, record_event, verify_chain

from .helpers import BaseAPITestCase


class AuditChainTests(BaseAPITestCase):
    def run_order_flow(self):
        listing = self.make_listing("A")
        order = self.place_order(listing["id"], "10").data
        self.as_user(self.admin).post(f"/api/v1/orders/{order['id']}/mark-delivered/")
        self.as_user(self.buyer).post(f"/api/v1/orders/{order['id']}/confirm-delivery/")
        return order

    def test_chain_links_and_verifies(self):
        self.run_order_flow()
        logs = list(AuditLog.objects.order_by("sequence"))
        self.assertGreaterEqual(len(logs), 9)
        self.assertEqual(logs[0].prev_hash, GENESIS_HASH)
        self.assertEqual([log.sequence for log in logs], list(range(1, len(logs) + 1)))
        for previous, current in zip(logs, logs[1:]):
            self.assertEqual(current.prev_hash, previous.hash)
        self.assertEqual(verify_chain(), {"valid": True, "checked": len(logs), "first_invalid_sequence": None, "problem": None})
        actions = [log.action for log in logs]
        for expected in ("batch.created", "batch.graded", "listing.published", "order.placed",
                         "escrow.hold", "order.delivered", "escrow.release"):
            self.assertIn(expected, actions)

    def test_hash_is_reproducible_from_canonical_form(self):
        entry = record_event("test.event", "thing", "42", {"b": 2, "a": "x"}, actor=self.admin)
        stored = AuditLog.objects.get(pk=entry.pk)
        recomputed = compute_hash(
            sequence=stored.sequence, timestamp=stored.timestamp, actor_id=stored.actor_id, action=stored.action,
            entity_type=stored.entity_type, entity_id=stored.entity_id, payload=stored.payload, prev_hash=stored.prev_hash,
        )
        self.assertEqual(recomputed, stored.hash)
        self.assertEqual(len(stored.hash), 64)

    def test_records_cannot_be_changed_through_the_orm(self):
        entry = record_event("test.event", "thing", "1", {})
        entry.action = "something.else"
        with self.assertRaises(PermissionError):
            entry.save()
        with self.assertRaises(PermissionError):
            entry.delete()
        with self.assertRaises(PermissionError):
            AuditLog.objects.all().update(action="x")
        with self.assertRaises(PermissionError):
            AuditLog.objects.all().delete()

    def _raw(self, sql, params):
        with connection.cursor() as cursor:
            cursor.execute(sql, params)

    def test_tampering_directly_in_the_database_is_detected(self):
        self.run_order_flow()
        target = AuditLog.objects.get(action="order.placed")
        self._raw("UPDATE audit_auditlog SET payload = %s WHERE id = %s", ['{"total_amount": "1.00"}', target.id])
        result = verify_chain()
        self.assertFalse(result["valid"])
        self.assertEqual(result["first_invalid_sequence"], target.sequence)
        self.assertEqual(result["problem"], "hash_mismatch")

    def test_deleting_a_row_is_detected(self):
        self.run_order_flow()
        self._raw("DELETE FROM audit_auditlog WHERE sequence = %s", [3])
        result = verify_chain()
        self.assertEqual((result["valid"], result["first_invalid_sequence"], result["problem"]), (False, 4, "sequence_gap"))

    def test_truncating_the_end_is_detected(self):
        self.run_order_flow()
        last = AuditLog.objects.order_by("-sequence").first().sequence
        self._raw("DELETE FROM audit_auditlog WHERE sequence = %s", [last])
        self.assertEqual(verify_chain()["problem"], "truncated")

    def test_audit_api_is_admin_only_and_read_only(self):
        self.run_order_flow()
        self.assertEqual(self.as_user(self.buyer).get("/api/v1/audit/logs/").status_code, 403)
        admin = self.as_user(self.admin)
        logs = admin.get("/api/v1/audit/logs/?entity_type=order")
        self.assertEqual(logs.status_code, 200)
        self.assertEqual({row["entity_type"] for row in logs.data["results"]}, {"order"})
        self.assertEqual(admin.post("/api/v1/audit/logs/", {}, format="json").status_code, 405)
        verify = admin.get("/api/v1/audit/logs/verify/")
        self.assertTrue(verify.data["valid"])


class AnalyticsAndHealthTests(BaseAPITestCase):
    def test_summary_numbers_match_the_database(self):
        listing = self.make_listing("A", quantity_kg="500", price_per_kg="40")
        self.make_listing("B", crop_name="Potato", region="Rangpur")
        self.create_batch(crop_name="Maize")
        done = self.place_order(listing["id"], "100").data
        self.place_order(listing["id"], "50")
        cancelled = self.place_order(listing["id"], "10", buyer=self.buyer2).data
        self.as_user(self.buyer2).post(f"/api/v1/orders/{cancelled['id']}/cancel/")
        self.as_user(self.admin).post(f"/api/v1/orders/{done['id']}/mark-delivered/")
        self.as_user(self.buyer).post(f"/api/v1/orders/{done['id']}/confirm-delivery/")

        self.assertEqual(self.as_user(self.buyer).get("/api/v1/analytics/summary/").status_code, 403)
        data = self.as_user(self.admin).get("/api/v1/analytics/summary/").data
        self.assertEqual(data["users"], {"total": 5, "buyers": 2, "agents": 2, "admins": 1})
        self.assertEqual(data["batches"]["total"], 3)
        self.assertEqual(data["batches"]["by_grade"], {"A": 1, "B": 1, "DISCARD": 0, "ungraded": 1})
        self.assertEqual(data["listings"]["active"], 2)
        self.assertEqual(data["orders"]["by_status"], {"placed": 1, "delivered": 0, "completed": 1, "cancelled": 1})
        self.assertEqual(data["orders"]["pending"], 1)
        self.assertEqual(data["orders"]["total_value"], "6000.00")
        self.assertEqual((data["escrow"]["held"], data["escrow"]["released"], data["escrow"]["refunded"]),
                         ("2000.00", "4000.00", "400.00"))
        self.assertTrue(data["escrow"]["is_simulated"])
        self.assertEqual({row["crop_name"] for row in data["by_crop"]}, {"Tomato", "Potato", "Maize"})

    def test_health_and_docs_are_public(self):
        self.client.logout()
        health = self.client.get("/api/v1/health/")
        self.assertEqual((health.status_code, health.data["status"]), (200, "ok"))
        self.assertEqual(self.client.get("/api/schema/").status_code, 200)

    def test_unknown_url_and_bad_json(self):
        self.assertEqual(self.as_user(self.buyer).get("/api/v1/orders/not-a-uuid/").status_code, 404)
        bad = self.as_user(self.agent).post("/api/v1/batches/", "{not json", content_type="application/json")
        self.assertEqual(bad.status_code, 400)
        self.assertIn("error", bad.data)
