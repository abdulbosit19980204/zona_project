"""Xost loyihada: path("api/onec/", include("onec.urls"))."""
from django.urls import path

from . import views

app_name = "onec"

urlpatterns = [
    path("connections/", views.connections, name="connections"),
    path("connections/<str:code>/", views.connection, name="connection"),
    path("connections/<str:code>/check/", views.check, name="check"),
]
