"""Xost loyihada: path("api/nsi/", include("nsi.urls"))."""
from django.urls import path

from . import views

app_name = "nsi"

urlpatterns = [
    path("bootstrap/", views.bootstrap),
    path("ack/", views.ack),
    path("s/<str:section>/", views.items),
    path("s/<str:section>/facets/", views.facets),
    path("s/<str:section>/bulk/", views.bulk),
    path("items/<int:pk>/", views.item),
    path("items/<int:pk>/decide/", views.decide),
    path("undo/", views.undo),
    path("lookup/", views.lookup),
    path("history/", views.history),
    path("stats/", views.stats),
    path("batches/", views.batches),
    path("import/", views.import_file),
    path("export/<str:kind>/", views.export_file),
    path("original/<str:kind>/", views.original_file),
    path("users/", views.users),
    path("users/<int:pk>/", views.user_detail),
]
