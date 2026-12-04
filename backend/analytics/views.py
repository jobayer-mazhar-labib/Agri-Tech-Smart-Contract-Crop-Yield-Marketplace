from decimal import Decimal

from django.db.models import Count, Sum
from django.db.models.functions import Coalesce
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import AgentProfile, User
from common.permissions import IsAdminRole
from crops.models import CropBatch
from escrow.models import EscrowAccount
from marketplace.models import Listing
from orders.models import Order

ZERO = Decimal("0.00")


def _money(queryset, field="amount"):
    return str(queryset.aggregate(total=Coalesce(Sum(field), ZERO))["total"].quantize(ZERO))


class AnalyticsSummaryView(APIView):
    """All numbers for the administrator dashboard, computed live from the database."""

    permission_classes = [IsAdminRole]

    @extend_schema(tags=["analytics"], responses=OpenApiResponse(description="See docs/API_CONTRACT.md for the exact shape."))
    def get(self, request):
        orders_by_status = dict(Order.objects.values_list("status").annotate(n=Count("id")))
        agents_by_status = dict(AgentProfile.objects.values_list("approval_status").annotate(n=Count("id")))
        escrow_by_state = dict(EscrowAccount.objects.values_list("state").annotate(n=Count("id")))
        active_orders = Order.objects.exclude(status=Order.Status.CANCELLED)

        return Response({
            "users": {
                "total": User.objects.count(),
                "buyers": User.objects.filter(role=User.Role.BUYER).count(),
                "agents": User.objects.filter(role=User.Role.AGENT).count(),
                "admins": User.objects.filter(role=User.Role.ADMIN).count(),
            },
            "agents_by_status": {s: agents_by_status.get(s, 0) for s in AgentProfile.Status.values},
            "batches": {
                "total": CropBatch.objects.count(),
                "by_grade": {
                    "A": CropBatch.objects.filter(grade="A").count(),
                    "B": CropBatch.objects.filter(grade="B").count(),
                    "DISCARD": CropBatch.objects.filter(grade="DISCARD").count(),
                    "ungraded": CropBatch.objects.filter(grade__isnull=True).count(),
                },
            },
            "listings": {
                "total": Listing.objects.count(),
                "active": Listing.objects.filter(status=Listing.Status.ACTIVE).count(),
                "sold_out": Listing.objects.filter(status=Listing.Status.SOLD_OUT).count(),
                "withdrawn": Listing.objects.filter(status=Listing.Status.WITHDRAWN).count(),
            },
            "orders": {
                "total": Order.objects.count(),
                "pending": orders_by_status.get("placed", 0) + orders_by_status.get("delivered", 0),
                "by_status": {s: orders_by_status.get(s, 0) for s in Order.Status.values},
                "total_value": _money(active_orders, "total_amount"),
            },
            "escrow": {
                "is_simulated": True,
                "currency": "BDT",
                "by_state": {s: escrow_by_state.get(s, 0) for s in EscrowAccount.State.values},
                "held": _money(EscrowAccount.objects.filter(state__in=EscrowAccount.HOLDING_STATES)),
                "released": _money(EscrowAccount.objects.filter(state=EscrowAccount.State.RELEASED)),
                "refunded": _money(EscrowAccount.objects.filter(state=EscrowAccount.State.CANCELLED)),
            },
            "by_crop": [
                {"crop_name": row["crop_name"], "batches": row["batches"], "quantity_kg": str(row["quantity"])}
                for row in CropBatch.objects.values("crop_name")
                .annotate(batches=Count("id"), quantity=Coalesce(Sum("quantity_kg"), ZERO))
                .order_by("-quantity")[:20]
            ],
            "by_region": [
                {"region": row["region"], "batches": row["batches"], "quantity_kg": str(row["quantity"])}
                for row in CropBatch.objects.values("region")
                .annotate(batches=Count("id"), quantity=Coalesce(Sum("quantity_kg"), ZERO))
                .order_by("-quantity")[:20]
            ],
            "sales_by_crop": [
                {"crop_name": row["listing__batch__crop_name"], "orders": row["orders"],
                 "quantity_kg": str(row["quantity"]), "value": str(row["value"])}
                for row in active_orders.values("listing__batch__crop_name")
                .annotate(orders=Count("id"), quantity=Coalesce(Sum("quantity_kg"), ZERO),
                          value=Coalesce(Sum("total_amount"), ZERO))
                .order_by("-value")[:20]
            ],
        })
