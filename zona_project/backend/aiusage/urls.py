"""Xost loyihada: path("api/aiusage/", include("aiusage.urls"))."""
from django.urls import path

from . import views

app_name = "aiusage"

urlpatterns = [
    path("enroll/", views.enroll),
    path("heartbeat/", views.heartbeat),
    path("ingest/", views.ingest),
    path("otlp/v1/metrics", views.otlp_metrics),
    path("otlp/v1/metrics/", views.otlp_metrics),
    path("enroll-codes/", views.enroll_codes),
    path("devices/", views.devices),
    path("devices/<int:pk>/", views.device_detail),
    path("accounts/", views.accounts),
    path("accounts/<int:pk>/", views.account_detail),
    path("summary/", views.summary),
    path("timeseries/", views.timeseries),
]
