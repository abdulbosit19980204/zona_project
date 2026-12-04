"""HR2: /api/hr/ — kadr tanlash va bog'lash (modul huquqi har yozuv turi bo'yicha view ichida)."""
from django.urls import path

from . import hr_views

urlpatterns = [
    path("people/", hr_views.people_search, name="hr-people"),
    path("link/", hr_views.link_view, name="hr-link"),
    path("cards/", hr_views.cards_view, name="hr-cards"),
]
