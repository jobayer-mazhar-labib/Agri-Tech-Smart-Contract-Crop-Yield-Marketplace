import django_filters
from django.db.models import F, Max, Min
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from common.permissions import IsAdminRole, is_admin

from .models import Listing
from .serializers import ListingSerializer, MarketplaceFacetsSerializer
from .services import withdraw_listing


class ListingFilter(django_filters.FilterSet):
    crop_name = django_filters.CharFilter(field_name="batch__crop_name", lookup_expr="iexact")
    region = django_filters.CharFilter(field_name="batch__region", lookup_expr="iexact")
    grade = django_filters.CharFilter(field_name="batch__grade", lookup_expr="iexact")
    min_price = django_filters.NumberFilter(field_name="price_per_kg", lookup_expr="gte")
    max_price = django_filters.NumberFilter(field_name="price_per_kg", lookup_expr="lte")

    class Meta:
        model = Listing
        fields = ["crop_name", "region", "grade", "min_price", "max_price"]


@extend_schema(tags=["marketplace"])
class ListingViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Marketplace listings.

    Buyers and agents only ever see ACTIVE listings. Administrators can add
    `?status=all` (or sold_out / withdrawn) to see the rest.
    """

    serializer_class = ListingSerializer
    permission_classes = [IsAuthenticated]
    filterset_class = ListingFilter
    search_fields = ["batch__crop_name", "batch__region"]
    ordering_fields = ["price_per_kg", "harvest_date", "published_at", "available_quantity_kg"]
    ordering = ["-published_at"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Listing.objects.none()  # only while generating API docs
        if getattr(self, "swagger_fake_view", False):
            return Listing.objects.none()  # schema generation only
        queryset = (
            Listing.objects.select_related("batch", "batch__agent")
            .prefetch_related("batch__photos", "batch__gradings")
            .annotate(harvest_date=F("batch__harvest_date"))  # lets clients sort with ?ordering=harvest_date
        )
        status_param = self.request.query_params.get("status")
        if is_admin(self.request.user) and status_param:
            return queryset if status_param == "all" else queryset.filter(status=status_param)
        if self.action == "retrieve" and is_admin(self.request.user):
            return queryset
        return queryset.filter(status=Listing.Status.ACTIVE)

    @extend_schema(responses=MarketplaceFacetsSerializer, filters=False)
    @action(detail=False, methods=["get"], pagination_class=None, filter_backends=[])
    def facets(self, request):
        """Values for the filter drop-downs, taken from the active listings."""
        active = Listing.objects.filter(status=Listing.Status.ACTIVE)
        prices = active.aggregate(min_price=Min("price_per_kg"), max_price=Max("price_per_kg"))
        return Response({
            "crops": sorted(set(active.values_list("batch__crop_name", flat=True))),
            "regions": sorted(set(active.values_list("batch__region", flat=True))),
            "grades": ["A", "B"],
            "min_price": prices["min_price"],
            "max_price": prices["max_price"],
        })

    @extend_schema(request=None, responses=ListingSerializer)
    @action(detail=True, methods=["post"], permission_classes=[IsAdminRole])
    def withdraw(self, request, pk=None):
        listing = withdraw_listing(self.get_object(), actor=request.user)
        return Response(self.get_serializer(Listing.objects.get(pk=listing.pk)).data)
