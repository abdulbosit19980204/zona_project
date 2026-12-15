"""Huquqlar: administrator (hammasi) yoki har modulda alohida daraja — ko'rish / tahrirlash / to'liq (zona.modules).

Viewer / editor / admin tekshiruvlari so'rov tegishli modulning darajasiga qarab hisoblanadi; ruxsat berilmagan modul — yopiq."""
from rest_framework.permissions import SAFE_METHODS, BasePermission

from . import conf
from .models import Profile

RANK = {Profile.INVENTORY: 0, Profile.NSI: 0, Profile.AIUSAGE: 0, Profile.VIEWER: 1, Profile.EDITOR: 2, Profile.ADMIN: 3}


def role_of(user):
    if not user or not user.is_authenticated:
        return None
    if user.is_superuser:
        return Profile.ADMIN
    profile = getattr(user, "zona_profile", None)
    if profile is None:
        from .modules import explicit
        # profilsiz login (masalan Django admin orqali) — hech qaysi modulga ruxsat yo'q, administrator beradi
        profile, _ = Profile.objects.get_or_create(user=user, defaults={"role": Profile.VIEWER, "modules": explicit({})})
    return profile.role


def has_role(request, role):
    """Huquq modul bo'yicha: so'rov qaysi modulga tegishli bo'lsa — foydalanuvchining shu moduldagi darajasi
    (ko'rish = viewer, tahrirlash = editor, to'liq = admin). Moduldan tashqari yo'l: admin — faqat butun tizim administratori,
    ko'rish/tahrirlash — kamida bitta modulda shu daraja. Administrator — hamma joyda."""
    from . import modules
    user = getattr(request, "user", None)
    current = role_of(user)
    if current is None:
        return role == Profile.VIEWER and conf.get("PUBLIC_READ") and request.method in SAFE_METHODS
    if current == Profile.ADMIN:
        return True
    need = RANK[role]
    key = modules.module_of(getattr(request, "path", "") or "")
    if key:
        return modules.LEVEL_RANK[modules.level(user, key)] >= need
    if role == Profile.ADMIN:
        return False
    return any(modules.LEVEL_RANK[v] >= need for v in modules.levels(user, floor=False).values())


class CanView(BasePermission):
    """O'qish va savol berish (qidiruv, AI yo'naltirish)."""

    def has_permission(self, request, view):
        return has_role(request, Profile.VIEWER)


class ReadOrEdit(BasePermission):
    """O'qish: viewer; yozish: editor."""

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return has_role(request, Profile.VIEWER)
        return has_role(request, Profile.EDITOR)


class IsZonaAdmin(BasePermission):
    def has_permission(self, request, view):
        return has_role(request, Profile.ADMIN)


class IsAuthenticatedUser(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)
