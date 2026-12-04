from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.routers import DefaultRouter

from accounts.views import AgentViewSet, LoginView, MeView, RefreshView, RegisterView
from analytics.views import AnalyticsSummaryView
from audit.views import AuditLogViewSet
from common.views import HealthView
from crops.views import CropBatchViewSet
from escrow.views import EscrowAccountViewSet
from marketplace.views import ListingViewSet
from orders.views import OrderViewSet

router = DefaultRouter()
router.register("agents", AgentViewSet, basename="agent")
router.register("batches", CropBatchViewSet, basename="batch")
router.register("marketplace/listings", ListingViewSet, basename="listing")
router.register("orders", OrderViewSet, basename="order")
router.register("escrow/accounts", EscrowAccountViewSet, basename="escrow-account")
router.register("audit/logs", AuditLogViewSet, basename="audit-log")

api_v1 = [
    path("health/", HealthView.as_view(), name="health"),
    path("auth/login/", LoginView.as_view(), name="login"),
    path("auth/refresh/", RefreshView.as_view(), name="token-refresh"),
    path("auth/register/", RegisterView.as_view(), name="register"),
    path("auth/me/", MeView.as_view(), name="me"),
    path("analytics/summary/", AnalyticsSummaryView.as_view(), name="analytics-summary"),
    path("", include(router.urls)),
]

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include(api_v1)),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
]

if settings.SERVE_MEDIA:
    urlpatterns += [
        re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
    ]
