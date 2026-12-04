"""Real multi-threaded tests. They need row locking, so they only run on
PostgreSQL (SQLite has no SELECT ... FOR UPDATE):

    DATABASE_URL=postgres://user:pass@localhost:5432/agritech python manage.py test tests.test_concurrency
"""
import threading
import uuid
from datetime import date
from decimal import Decimal
from unittest import skipUnless

from django.db import connection, connections
from django.test import TransactionTestCase

from accounts.models import AgentProfile, User
from audit.models import AuditLog
from audit.services import record_event, verify_chain
from crops.models import CropBatch
from marketplace.models import Listing
from orders import services
from orders.models import Order

IS_POSTGRES = connection.vendor == "postgresql"


def run_in_threads(functions):
    errors = []

    def wrap(function):
        try:
            function()
        except Exception as exc:  # collected and inspected by the test
            errors.append(exc)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=wrap, args=(f,)) for f in functions]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return errors


@skipUnless(IS_POSTGRES, "needs PostgreSQL row locks")
class ConcurrencyTests(TransactionTestCase):
    def setUp(self):
        agent = User.objects.create_user("agent", password="x-not-used-1A", role="agent")
        AgentProfile.objects.create(user=agent, region="Bogura", approval_status="approved")
        batch = CropBatch.objects.create(
            agent=agent, client_uuid=uuid.uuid4(), crop_name="Tomato", region="Bogura",
            quantity_kg="500.00", price_per_kg="40.00", harvest_date=date.today(), grade="A",
        )
        self.listing = Listing.objects.create(batch=batch, price_per_kg="40.00", available_quantity_kg="500.00")
        self.buyers = [User.objects.create_user(f"buyer{i}", password="x-not-used-1A", role="buyer") for i in range(6)]

    def test_simultaneous_orders_cannot_oversell(self):
        # Six buyers each try to take 300 kg of a 500 kg listing at the same moment.
        def order(buyer):
            return lambda: services.place_order(
                buyer=buyer, listing_id=self.listing.id, quantity_kg=Decimal("300.00"), delivery_address="Dhaka")

        errors = run_in_threads([order(b) for b in self.buyers])
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(len(errors), 5)
        self.assertEqual(Listing.objects.get(pk=self.listing.id).available_quantity_kg, Decimal("200.00"))
        self.assertTrue(verify_chain()["valid"])

    def test_simultaneous_audit_writes_keep_one_unbroken_chain(self):
        errors = run_in_threads([
            (lambda i=i: [record_event("test.parallel", "test", f"{i}-{n}", {"n": n}) for n in range(10)])
            for i in range(8)
        ])
        self.assertEqual(errors, [])
        self.assertEqual(list(AuditLog.objects.values_list("sequence", flat=True)), list(range(1, 81)))
        self.assertEqual(verify_chain(), {"valid": True, "checked": 80, "first_invalid_sequence": None, "problem": None})
