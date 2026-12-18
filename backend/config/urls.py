from django.contrib import admin
from django.conf import settings
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/", include("apps.accounts.urls")),
    path("api/core/", include("apps.core.urls")),
    path("api/billing/", include("apps.billing.urls")),
    path("api/crm/", include("apps.crm.urls")),
    path("api/scheduling/", include("apps.scheduling.urls")),
    path("api/dashboard/", include("apps.dashboard.urls")),
    path("api/ai/", include("apps.ai.urls")),
    path("api/phase4/", include("apps.phase4.urls")),
    path("api/assistant/", include("apps.assistant.urls")),
    path("api/sites/", include("apps.sites.urls")),
    path("api/messaging/", include("apps.messaging.urls")),
]

if getattr(settings, "SITES_PATH_ROUTES", False):
    urlpatterns += [path("", include("apps.sites.public_urls"))]
