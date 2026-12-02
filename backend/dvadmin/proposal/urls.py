from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    InsurerPortalViewSet,
    access,
    internal_users,
    job_detail,
    job_pdf,
    jobs,
    portal_options,
    product_options,
    tenant_portal_detail,
    tenant_portals,
    tenant_users,
)

router = DefaultRouter()
router.register("admin/portals", InsurerPortalViewSet, basename="insurer-portals")

urlpatterns = [
    path("access/", access, name="proposal-access"),
    path("portals/", portal_options, name="proposal-portal-options"),
    path("products/", product_options, name="proposal-product-options"),
    path("admin/internal-users/", internal_users, name="proposal-internal-users"),
    path("tenant/portals/", tenant_portals, name="proposal-tenant-portals"),
    path("tenant/portals/<int:pk>/", tenant_portal_detail, name="proposal-tenant-portal-detail"),
    path("tenant/users/", tenant_users, name="proposal-tenant-users"),
    path("jobs/", jobs, name="proposal-jobs"),
    path("jobs/<int:job_id>/", job_detail, name="proposal-job-detail"),
    path("jobs/<int:job_id>/pdf/", job_pdf, name="proposal-job-pdf"),
    path("", include(router.urls)),
]
