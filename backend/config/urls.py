from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

from analytics.views import create_event

urlpatterns = [
    path("admin/", admin.site.urls),
    path("analytics/", include("analytics.urls")),
    path("api/events/", create_event, name="event-create"),
    re_path(
        r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}
    ),
]
