from django.contrib import admin
from zona.modules import modules_view
from django.urls import include, path

from support import views as support_views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/modules/", modules_view, name="modules"),  # boshqaruv markazidagi o'chirish-yoqish holati
    path("api/home/", support_views.home_view, name="home"),  # bosh sahifa — butun tizim tahlili (H)
    path("api/support/", include("support.urls")),
    path("api/aiusage/", include("aiusage.urls")),
    path("api/nsi/", include("nsi.urls")),
    path("api/inventory/", include("inventory.urls")),
    path("api/auth/prbc/", include("prbc.auth_urls")),  # PRBC orqali panelga kirish (telefon + parol, Telegram)
    path("api/prbc/", include("prbc.urls")),
    path("api/hr/", include("prbc.hr_urls")),  # HR2: kadr tanlash va bog'lash (huquq — yozuv turi moduli bo'yicha)
    path("api/onec/", include("onec.urls")),
    path("api/docs/", include("zona.docs")),  # qo'llanma (docs/manual/*.md)
    path("", include("zona.urls")),  # boshqa loyihada odatda: path("zona/", include("zona.urls"))
]
