from django.core.cache import cache
from rest_framework.test import APIClient

from accounts.models import User

from .helpers import PASSWORD, BaseAPITestCase


class AuthTests(BaseAPITestCase):
    def setUp(self):
        super().setUp()
        cache.clear()  # reset the login throttle between tests
        self.anon = APIClient()

    def test_login_returns_tokens_and_user(self):
        response = self.anon.post("/api/v1/auth/login/", {"username": "buyer1", "password": PASSWORD}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)
        self.assertEqual(response.data["user"]["role"], "buyer")
        self.assertNotIn("password", response.data["user"])

    def test_invalid_login_is_rejected_with_standard_error(self):
        response = self.anon.post("/api/v1/auth/login/", {"username": "buyer1", "password": "wrong"}, format="json")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.data["error"]["code"], "no_active_account")

    def test_access_token_works_and_refresh_issues_new_one(self):
        tokens = self.anon.post("/api/v1/auth/login/", {"username": "agent1", "password": PASSWORD}, format="json").data
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        me = client.get("/api/v1/auth/me/")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.data["agent_profile"]["approval_status"], "approved")
        refreshed = self.anon.post("/api/v1/auth/refresh/", {"refresh": tokens["refresh"]}, format="json")
        self.assertEqual(refreshed.status_code, 200)
        self.assertIn("access", refreshed.data)

    def test_protected_endpoint_requires_token(self):
        response = self.anon.get("/api/v1/auth/me/")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.data["error"]["code"], "not_authenticated")

    def test_garbage_token_is_rejected(self):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION="Bearer not-a-real-token")
        response = client.get("/api/v1/auth/me/")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.data["error"]["code"], "token_not_valid")

    def test_register_buyer(self):
        response = self.anon.post("/api/v1/auth/register/", {
            "username": "newbuyer", "password": "Gr33n-Harvest-77", "role": "buyer", "full_name": "New Buyer",
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        user = User.objects.get(username="newbuyer")
        self.assertNotEqual(user.password, "Gr33n-Harvest-77")  # hashed
        self.assertTrue(user.check_password("Gr33n-Harvest-77"))

    def test_register_agent_starts_pending_and_needs_region(self):
        body = {"username": "newagent", "password": "Gr33n-Harvest-77", "role": "agent"}
        missing = self.anon.post("/api/v1/auth/register/", body, format="json")
        self.assertEqual(missing.status_code, 400)
        self.assertIn("region", missing.data["error"]["details"])
        ok = self.anon.post("/api/v1/auth/register/", {**body, "region": "Rajshahi"}, format="json")
        self.assertEqual(ok.status_code, 201)
        self.assertEqual(ok.data["agent_profile"]["approval_status"], "pending")

    def test_cannot_register_as_admin_or_with_weak_password(self):
        admin = self.anon.post("/api/v1/auth/register/", {"username": "x1", "password": "Gr33n-Harvest-77", "role": "admin"}, format="json")
        self.assertEqual(admin.status_code, 400)
        weak = self.anon.post("/api/v1/auth/register/", {"username": "x2", "password": "12345678", "role": "buyer"}, format="json")
        self.assertEqual(weak.status_code, 400)
        self.assertIn("password", weak.data["error"]["details"])

    def test_profile_update_cannot_change_role(self):
        response = self.as_user(self.buyer).patch("/api/v1/auth/me/", {"full_name": "Renamed", "role": "admin"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.buyer.refresh_from_db()
        self.assertEqual(self.buyer.full_name, "Renamed")
        self.assertEqual(self.buyer.role, "buyer")


class AgentApprovalTests(BaseAPITestCase):
    def test_only_admin_can_list_agents(self):
        self.assertEqual(self.as_user(self.buyer).get("/api/v1/agents/").status_code, 403)
        self.assertEqual(self.as_user(self.agent).get("/api/v1/agents/").status_code, 403)
        response = self.as_user(self.admin).get("/api/v1/agents/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 2)

    def test_approve_reject_suspend_workflow(self):
        pending = self.make_agent("agent3", "pending")
        admin = self.as_user(self.admin)
        filtered = admin.get("/api/v1/agents/?approval_status=pending")
        self.assertEqual([a["username"] for a in filtered.data["results"]], ["agent3"])

        approved = admin.post(f"/api/v1/agents/{pending.id}/approve/", {"note": "ID checked"}, format="json")
        self.assertEqual(approved.status_code, 200, approved.data)
        self.assertEqual(approved.data["approval_status"], "approved")

        again = admin.post(f"/api/v1/agents/{pending.id}/reject/", {}, format="json")
        self.assertEqual(again.status_code, 409)
        self.assertEqual(again.data["error"]["code"], "invalid_agent_transition")

        suspended = admin.post(f"/api/v1/agents/{pending.id}/suspend/", {}, format="json")
        self.assertEqual(suspended.data["approval_status"], "suspended")

    def test_unapproved_agent_cannot_create_batch(self):
        pending = self.make_agent("agent4", "pending")
        response = self.as_user(pending).post("/api/v1/batches/", self.batch_payload(), format="json")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["error"]["code"], "agent_not_approved")
