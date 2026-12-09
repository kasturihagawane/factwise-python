"""Root URL configuration."""

from django.urls import include, path

from api.views import api_root

urlpatterns = [
    path("", api_root, name="home"),  # API homepage: http://127.0.0.1:8000/
    path("api/", include("api.urls")),
]

handler404 = "api.views.not_found"
handler500 = "api.views.server_error"
