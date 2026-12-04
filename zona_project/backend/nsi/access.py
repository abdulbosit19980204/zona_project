"""Modulga kirish: har bo'lim alohida. Zona administratori — boshqaruvchi.

manager — hamma bo'lim, import, dostup; editor — faqat o'z bo'limlarida qaror; viewer — faqat ko'rish.
Zona'da «nsi» rolidagi login platformaning boshqa sahifa va API'lariga kira olmaydi (RANK da 0 daraja).
"""
from rest_framework.permissions import BasePermission

from .models import Access, Ack

SECTIONS = ["goods_star", "goods_supp", "goods_dms", "dup_star", "dup_supp", "dup_food", "dup_nonfood",
            "merged_star", "merged_supp",
            "units_pairs", "units_nx", "wh"]

WARN_VERSION = 1
WARN_UZ = ("Baza tozalovi aynan shu yerda siz belgilagan qarorlar bo'yicha amalga oshiriladi. "
           "Bundan keyin chiqadigan xatolar uchun qarorni belgilagan xodim javobgar.")
WARN_RU = ("Очистка базы выполняется именно по решениям, которые вы отметите здесь. "
           "За ошибки, возникшие после этого, отвечает сотрудник, отметивший решение.")


def is_admin(user):
    from zona.models import Profile
    from zona.permissions import role_of
    return role_of(user) == Profile.ADMIN


def access_of(user):
    if not user or not user.is_authenticated:
        return None
    if not hasattr(user, "_nsi_access"):
        user._nsi_access = Access.objects.filter(user=user).first()
    return user._nsi_access


def level_of(user):
    if not user or not user.is_authenticated or not user.is_active:
        return None
    from zona import modules
    mod = modules.level(user, "nsi")  # modul darajasi — yuqori chegara
    if mod is None:
        return None
    if mod == modules.FULL:
        return Access.MANAGER
    acc = access_of(user)
    if not acc:
        return None  # bo'limlar NSI ichida beriladi
    if mod == modules.VIEW:
        return Access.VIEWER
    return Access.EDITOR if acc.level == Access.MANAGER else acc.level


def sections_of(user):
    level = level_of(user)
    if level is None:
        return []
    if level == Access.MANAGER:
        return list(SECTIONS)
    allowed = set(access_of(user).sections or [])
    return [s for s in SECTIONS if s in allowed]


def can_edit(user, section):
    return level_of(user) in (Access.MANAGER, Access.EDITOR) and section in sections_of(user)


def acked(user):
    return Ack.objects.filter(user=user, version=WARN_VERSION).exists()


class HasNsi(BasePermission):
    message = "NSI bo'limiga ruxsatingiz yo'q."

    def has_permission(self, request, view):
        return level_of(request.user) is not None


class IsManager(BasePermission):
    message = "Bu amal faqat NSI boshqaruvchisi uchun."

    def has_permission(self, request, view):
        return level_of(request.user) == Access.MANAGER
