import uuid
from datetime import date, timedelta
from decimal import Decimal

from accounts.models import AgentProfile
from escrow import services as escrow_services
from escrow.models import EscrowAccount, EscrowEntry
from marketplace.models import Listing
from orders.models import Order

from .helpers import BaseAPITestCase


class PublishTests(BaseAPITestCase):
    def test_publish_requires_admin_grade_photo_and_approved_agent(self):
        batch = self.create_batch()
        url = f"/api/v1/batches/{batch['id']}/publish/"
        admin = self.as_user(self.admin)
        self.assertEqual(self.as_user(self.agent).post(url).status_code, 403)

        ungraded = admin.post(url)
        self.assertEqual(ungraded.status_code, 409)
        self.assertEqual(ungraded.data["error"]["code"], "not_eligible")

        admin.post(f"/api/v1/batches/{batch['id']}/manual-grade/", {"grade": "A"}, format="json")
        self.assertEqual(admin.post(url).status_code, 409)  # no photo yet
        self.upload_photo(batch["id"])

        AgentProfile.objects.filter(user=self.agent).update(approval_status="suspended")
        self.assertEqual(admin.post(url).status_code, 409)
        AgentProfile.objects.filter(user=self.agent).update(approval_status="approved")

        published = admin.post(url)
        self.assertEqual(published.status_code, 201, published.data)
        self.assertEqual(published.data["available_quantity_kg"], "500.00")
        self.assertEqual(published.data["grade_source"], "manual")
        twice = admin.post(url)
        self.assertEqual(twice.data["error"]["code"], "already_listed")

    def test_discard_batches_cannot_be_listed(self):
        batch = self.create_batch()
        self.upload_photo(batch["id"])
        admin = self.as_user(self.admin)
        admin.post(f"/api/v1/batches/{batch['id']}/manual-grade/", {"grade": "DISCARD"}, format="json")
        self.assertEqual(admin.post(f"/api/v1/batches/{batch['id']}/publish/").status_code, 409)


class MarketplaceTests(BaseAPITestCase):
    def setUp(self):
        super().setUp()
        old = (date.today() - timedelta(days=10)).isoformat()
        self.tomato = self.make_listing("A", crop_name="Tomato", region="Bogura", price_per_kg="40")
        self.potato = self.make_listing("B", crop_name="Potato", region="Rangpur", price_per_kg="22", harvest_date=old)
        self.pepper = self.make_listing("A", crop_name="Bell Pepper", region="Bogura", price_per_kg="120")
        self.client_buyer = self.as_user(self.buyer)

    def names(self, query=""):
        response = self.client_buyer.get(f"/api/v1/marketplace/listings/{query}")
        self.assertEqual(response.status_code, 200, response.data)
        return [item["crop_name"] for item in response.data["results"]]

    def test_requires_login(self):
        self.client.logout()
        self.assertEqual(self.client.get("/api/v1/marketplace/listings/").status_code, 401)

    def test_search_and_filters(self):
        self.assertCountEqual(self.names(), ["Tomato", "Potato", "Bell Pepper"])
        self.assertEqual(self.names("?search=pot"), ["Potato"])
        self.assertCountEqual(self.names("?region=bogura"), ["Tomato", "Bell Pepper"])
        self.assertEqual(self.names("?grade=B"), ["Potato"])
        self.assertEqual(self.names("?crop_name=tomato"), ["Tomato"])
        self.assertCountEqual(self.names("?min_price=30&max_price=100"), ["Tomato"])
        self.assertEqual(self.names("?region=Bogura&grade=A&max_price=50"), ["Tomato"])
        self.assertEqual(self.names("?search=mango"), [])

    def test_sorting_and_pagination(self):
        self.assertEqual(self.names("?ordering=price_per_kg"), ["Potato", "Tomato", "Bell Pepper"])
        self.assertEqual(self.names("?ordering=-price_per_kg"), ["Bell Pepper", "Tomato", "Potato"])
        self.assertEqual(self.names("?ordering=harvest_date")[0], "Potato")
        page = self.client_buyer.get("/api/v1/marketplace/listings/?page_size=2&ordering=price_per_kg")
        self.assertEqual(page.data["count"], 3)
        self.assertEqual(len(page.data["results"]), 2)
        self.assertIsNotNone(page.data["next"])

    def test_detail_and_facets(self):
        detail = self.client_buyer.get(f"/api/v1/marketplace/listings/{self.tomato['id']}/")
        self.assertEqual(detail.status_code, 200)
        for field in ("crop_name", "grade", "grade_confidence", "harvest_date", "region", "latitude", "photos", "price_per_kg"):
            self.assertIn(field, detail.data)
        self.assertEqual(len(detail.data["photos"]), 1)
        facets = self.client_buyer.get("/api/v1/marketplace/listings/facets/")
        self.assertEqual(facets.data["crops"], ["Bell Pepper", "Potato", "Tomato"])
        self.assertEqual(facets.data["regions"], ["Bogura", "Rangpur"])

    def test_withdrawn_listing_hidden_from_buyers(self):
        admin = self.as_user(self.admin)
        self.assertEqual(self.client_buyer.post(f"/api/v1/marketplace/listings/{self.potato['id']}/withdraw/").status_code, 403)
        self.assertEqual(admin.post(f"/api/v1/marketplace/listings/{self.potato['id']}/withdraw/").status_code, 200)
        self.assertNotIn("Potato", self.names())
        self.assertEqual(self.client_buyer.get(f"/api/v1/marketplace/listings/{self.potato['id']}/").status_code, 404)
        self.assertEqual(admin.get("/api/v1/marketplace/listings/?status=all").data["count"], 3)


class OrderTests(BaseAPITestCase):
    def setUp(self):
        super().setUp()
        self.listing = self.make_listing("A", quantity_kg="500", price_per_kg="42.50")

    def test_place_order_computes_total_reserves_stock_and_opens_escrow(self):
        response = self.place_order(self.listing["id"], "120.50")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["total_amount"], "5121.25")  # 120.50 x 42.50
        self.assertEqual(response.data["status"], "placed")
        self.assertEqual(response.data["escrow_state"], "awaiting_delivery")
        self.assertEqual(Listing.objects.get(pk=self.listing["id"]).available_quantity_kg, Decimal("379.50"))

    def test_client_cannot_set_price_or_total(self):
        response = self.place_order(self.listing["id"], "10", total_amount="1.00", unit_price="0.01")
        self.assertEqual(response.data["total_amount"], "425.00")

    def test_quantity_validation(self):
        too_much = self.place_order(self.listing["id"], "500.01")
        self.assertEqual(too_much.status_code, 400)
        self.assertIn("quantity_kg", too_much.data["error"]["details"])
        self.assertEqual(self.place_order(self.listing["id"], "0").status_code, 400)
        self.assertEqual(self.place_order(self.listing["id"], "-3").status_code, 400)
        self.assertEqual(self.place_order(self.listing["id"], "abc").status_code, 400)
        self.assertEqual(self.place_order(str(uuid.uuid4()), "5").status_code, 404)
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(Listing.objects.get(pk=self.listing["id"]).available_quantity_kg, Decimal("500.00"))

    def test_no_overselling_and_sold_out(self):
        self.assertEqual(self.place_order(self.listing["id"], "300").status_code, 201)
        self.assertEqual(self.place_order(self.listing["id"], "300", buyer=self.buyer2).status_code, 400)
        self.assertEqual(self.place_order(self.listing["id"], "200", buyer=self.buyer2).status_code, 201)
        listing = Listing.objects.get(pk=self.listing["id"])
        self.assertEqual((listing.available_quantity_kg, listing.status), (Decimal("0.00"), "sold_out"))
        gone = self.place_order(self.listing["id"], "1")
        self.assertEqual(gone.status_code, 409)
        self.assertEqual(gone.data["error"]["code"], "listing_unavailable")

    def test_idempotency_key_prevents_double_order(self):
        key = str(uuid.uuid4())
        first = self.place_order(self.listing["id"], "50", idempotency_key=key)
        second = self.place_order(self.listing["id"], "50", idempotency_key=key)
        self.assertEqual((first.status_code, second.status_code), (201, 200))
        self.assertEqual(first.data["id"], second.data["id"])
        self.assertEqual(Listing.objects.get(pk=self.listing["id"]).available_quantity_kg, Decimal("450.00"))

    def test_roles(self):
        self.assertEqual(self.place_order(self.listing["id"], "5", buyer=self.agent).status_code, 403)
        self.assertEqual(self.place_order(self.listing["id"], "5", buyer=self.admin).status_code, 403)
        order = self.place_order(self.listing["id"], "5").data
        self.assertEqual(self.as_user(self.buyer2).get(f"/api/v1/orders/{order['id']}/").status_code, 404)
        self.assertEqual(self.as_user(self.buyer2).get("/api/v1/orders/").data["count"], 0)
        self.assertEqual(self.as_user(self.admin).get("/api/v1/orders/").data["count"], 1)
        self.assertEqual(self.as_user(self.buyer).post(f"/api/v1/orders/{order['id']}/mark-delivered/").status_code, 403)
        self.assertEqual(self.as_user(self.admin).post(f"/api/v1/orders/{order['id']}/confirm-delivery/").status_code, 403)

    def test_full_lifecycle_and_ledger(self):
        order = self.place_order(self.listing["id"], "100").data
        buyer, admin = self.as_user(self.buyer), self.as_user(self.admin)

        early = buyer.post(f"/api/v1/orders/{order['id']}/confirm-delivery/")
        self.assertEqual(early.status_code, 409)
        self.assertEqual(early.data["error"]["code"], "invalid_order_state")

        delivered = admin.post(f"/api/v1/orders/{order['id']}/mark-delivered/")
        self.assertEqual((delivered.data["status"], delivered.data["escrow_state"]), ("delivered", "delivered"))
        self.assertEqual(admin.post(f"/api/v1/orders/{order['id']}/mark-delivered/").status_code, 409)
        self.assertEqual(buyer.post(f"/api/v1/orders/{order['id']}/cancel/").status_code, 409)

        done = buyer.post(f"/api/v1/orders/{order['id']}/confirm-delivery/")
        self.assertEqual((done.data["status"], done.data["escrow_state"]), ("completed", "released"))
        self.assertIsNotNone(done.data["completed_at"])

        escrow = buyer.get(f"/api/v1/escrow/accounts/{order['escrow_id']}/")
        self.assertEqual(escrow.status_code, 200)
        self.assertTrue(escrow.data["is_simulated"])
        self.assertEqual(escrow.data["held_amount"], "0.00")
        self.assertEqual(
            [(e["entry_type"], e["to_state"], e["amount"]) for e in escrow.data["entries"]],
            [("open", "created", "0.00"), ("hold", "awaiting_delivery", "4250.00"),
             ("delivery", "delivered", "0.00"), ("confirmation", "buyer_confirmed", "0.00"),
             ("release", "released", "4250.00")],
        )
        self.assertEqual(self.as_user(self.buyer2).get(f"/api/v1/escrow/accounts/{order['escrow_id']}/").status_code, 404)

    def test_cancel_restores_stock_and_refunds(self):
        order = self.place_order(self.listing["id"], "500").data
        self.assertEqual(Listing.objects.get(pk=self.listing["id"]).status, "sold_out")
        cancelled = self.as_user(self.buyer).post(f"/api/v1/orders/{order['id']}/cancel/")
        self.assertEqual((cancelled.data["status"], cancelled.data["escrow_state"]), ("cancelled", "cancelled"))
        listing = Listing.objects.get(pk=self.listing["id"])
        self.assertEqual((listing.available_quantity_kg, listing.status), (Decimal("500.00"), "active"))
        last = EscrowEntry.objects.filter(escrow_id=order["escrow_id"]).last()
        self.assertEqual((last.entry_type, last.amount), ("refund", Decimal("21250.00")))


class EscrowRulesTests(BaseAPITestCase):
    def setUp(self):
        super().setUp()
        listing = self.make_listing("A")
        self.order = Order.objects.get(pk=self.place_order(listing["id"], "10").data["id"])
        self.escrow = self.order.escrow

    def test_illegal_transitions_are_rejected(self):
        from common.exceptions import ConflictError

        for target in (EscrowAccount.State.RELEASED, EscrowAccount.State.BUYER_CONFIRMED, EscrowAccount.State.CREATED):
            with self.assertRaises(ConflictError):
                escrow_services.transition(self.escrow, target, self.admin)
        self.escrow.refresh_from_db()
        self.assertEqual(self.escrow.state, "awaiting_delivery")
        self.assertEqual(self.escrow.entries.count(), 2)

    def test_ledger_entries_are_immutable(self):
        entry = self.escrow.entries.first()
        entry.amount = Decimal("999999")
        with self.assertRaises(PermissionError):
            entry.save()
        with self.assertRaises(PermissionError):
            entry.delete()
        with self.assertRaises(PermissionError):
            EscrowEntry.objects.filter(pk=entry.pk).update(amount=1)
        with self.assertRaises(PermissionError):
            EscrowEntry.objects.all().delete()

    def test_no_api_method_can_write_to_the_ledger(self):
        admin = self.as_user(self.admin)
        url = f"/api/v1/escrow/accounts/{self.escrow.id}/"
        for method in (admin.post, admin.put, admin.patch, admin.delete):
            self.assertEqual(method(url, {"state": "released"}, format="json").status_code, 405)
        self.assertEqual(self.as_user(self.agent).get("/api/v1/escrow/accounts/").status_code, 403)
