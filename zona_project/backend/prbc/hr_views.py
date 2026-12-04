"""HR2: kadr tanlash va bog'lash — modulga bog'liq bo'lmagan yo'l (/api/hr/): huquq har yozuv turi bo'yicha (hrlink.can_edit).
Xost loyihada: path("api/hr/", include("prbc.hr_urls"))."""
from django.db.models import Q
from rest_framework.response import Response

from zona.api import zona_api
from zona.permissions import IsAuthenticatedUser

from . import hrlink, people
from .models import Person


def _actor(request):
    return request.user.get_username()


def _target(request, data):
    target = data.get("target") or ""
    return target if target in hrlink.TARGETS else None


@zona_api(["GET"], [IsAuthenticatedUser])
def people_search(request):
    """?q=ism|tabel|telefon|bo'lim&target=member|inv_employee|tg_user — 10 tagacha kadr (holati bilan), shu turdagi bog'lanishi bilan."""
    target = _target(request, request.query_params)
    if not target or not hrlink.can_edit(request.user, target):
        return Response({"detail": "Ruxsat yo'q."}, status=403)
    q = " ".join((request.query_params.get("q") or "").split())
    if len(q) < 2:
        return Response({"items": []})
    qs = Person.objects.select_related(target).filter(
        Q(full_name__icontains=q) | Q(tab_number__icontains=q) | Q(phone__icontains=q) | Q(department__icontains=q)
        | Q(position__icontains=q) | Q(name_key__icontains=" ".join(people.name_tokens(q))))
    rows = qs.order_by("status", "full_name")[:10]
    items = []
    for p in rows:
        obj = getattr(p, target)
        items.append({**hrlink.card(p), "taken": {"id": obj.pk, "label": hrlink.label_of(target, obj)} if obj else None})
    return Response({"items": items})


@zona_api(["GET", "POST"], [IsAuthenticatedUser])
def link_view(request):
    """GET ?target&id — bog'langan kadr; POST {target, id, person: id|null, move?} — bog'lash / uzish (maydonlar kadrdan)."""
    data = request.query_params if request.method == "GET" else request.data
    target = _target(request, data)
    obj = hrlink.model_of(target).objects.filter(pk=data.get("id")).first() if target and str(data.get("id") or "").isdigit() else None
    if obj is None:
        return Response({"detail": "Topilmadi"}, status=404)
    if request.method == "GET":  # HR3: ko'rish — modulda ko'rish darajasi; tahrirlash huquqi javobda
        if not hrlink.can_view(request.user, target, obj):
            return Response({"detail": "Ruxsat yo'q."}, status=403)
        return Response({**hrlink.state(target, obj), "can_edit": hrlink.can_edit(request.user, target, obj)})
    if not hrlink.can_edit(request.user, target, obj):
        return Response({"detail": "Ruxsat yo'q."}, status=403)
    person = None
    if data.get("person"):
        person = Person.objects.filter(pk=data.get("person")).first()
        if person is None:
            return Response({"detail": "Kadr topilmadi"}, status=404)
    try:
        values = hrlink.link(target, obj, person, actor=_actor(request), move=bool(data.get("move")))
    except hrlink.Conflict as e:
        return Response({"detail": f"Bu kadr «{e.label}» ga bog'langan.", "taken": e.label}, status=409)
    obj.refresh_from_db()
    return Response({**hrlink.state(target, obj), "values": values, "can_edit": True})


@zona_api(["GET"], [IsAuthenticatedUser])
def cards_view(request):
    """HR3: ?target= — ro'yxatlar uchun {yozuv id: kadr kartasi} (bitta so'rovda; bo'shagan kadr belgisi shundan)."""
    target = _target(request, request.query_params)
    if not target or not hrlink.can_view(request.user, target):
        return Response({"detail": "Ruxsat yo'q."}, status=403)
    return Response({"items": hrlink.cards(request.user, target)})
