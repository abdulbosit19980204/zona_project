"""Xost loyihada: path("api/aiusage/", include("aiusage.urls"))."""
from django.urls import path

from . import views

app_name = "aiusage"

urlpatterns = [
    path("install.ps1", views.script, {"name": "install.ps1"}),
    path("agent.ps1", views.script, {"name": "agent.ps1"}),
    path("install.sh", views.script, {"name": "install.sh"}),
    path("agent.js", views.script, {"name": "agent.js"}),
    path("enroll/", views.enroll),
    path("heartbeat/", views.heartbeat),
    path("ingest/", views.ingest),
    path("inventory/", views.inventory_push),
    path("profile/", views.profile),
    path("people/", views.people),
    path("me/profile/", views.me_profile),
    path("otlp/v1/metrics", views.otlp_metrics),
    path("otlp/v1/metrics/", views.otlp_metrics),
    path("enroll-codes/", views.enroll_codes),
    path("devices/", views.devices),
    path("devices/<int:pk>/", views.device_detail),
    path("accounts/", views.accounts),
    path("accounts/<int:pk>/", views.account_detail),
    path("accounts/<int:pk>/merge/", views.account_merge),
    path("account-history/", views.account_history),
    path("account-stats/", views.account_stats),
    path("summary/", views.summary),
    path("users/", views.users),
    path("register/", views.register),
    path("me/devices/", views.me_devices),
    path("me/devices/<int:pk>/", views.me_device_detail),
    path("me/devices/<int:pk>/owner/", views.me_device_owner),
    path("me/analytics/", views.me_analytics),
    path("analytics/", views.analytics),
    path("report/", views.report),
    path("me/enroll-codes/", views.me_enroll_code),
    path("me/timeseries/", views.me_timeseries),
    path("me/summary/", views.me_summary),
    path("me/accounts/", views.me_accounts),
    path("me/breakdown/", views.me_breakdown),
    path("breakdown/", views.breakdown),
    path("planning/", views.planning),
    path("plans/", views.plans),
    path("limits/", views.limits),
    path("timeseries/", views.timeseries),
]
