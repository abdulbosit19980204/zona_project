"""/api/auth/prbc/ — PRBC orqali panelga kirish."""
from django.urls import path

from . import auth_views as v

urlpatterns = [
    path("", v.info),
    path("password/", v.password),
    path("web/start/", v.web_start),
    path("web/poll/", v.web_poll),
]
