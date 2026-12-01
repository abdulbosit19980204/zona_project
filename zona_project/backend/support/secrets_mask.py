"""O5 (PM 01.12 17:30): guruh xabaridagi parol bazaga, o'rganishga va AI'ga tushmaydi — saqlashdan OLDIN niqoblanadi.
Faqat qiymat yozilgan joy («Parol: Qwerty12», «пароль - 123456»); «parol ishlamayapti», «парол берин» — o'zgarmaydi."""
import re

MASK = "•••"
_WORD = r"(?:парол\w*|parol\w*|password|passwd|pwd|пасс|pass|пин[-\s]?код|pin[-\s]?kod|pin)"
# «parol: X», «пароль = X», «Parol — X», «🔑 Parol\nX» (belgi bilan)
_SEP_RX = re.compile(r"(?i)(?<!\w)(" + _WORD + r"\s*(?:/\s*\w+\s*)?[:=]\s*|" + _WORD + r"\s*[–—-]\s*(?=\S*\d))([^\s,;]{3,})")
# «parol Qwerty123», «пароль 123456» — belgisiz: raqamli qiymat (kamida 4 belgi, ichida raqam)
_BARE_RX = re.compile(r"(?i)(?<!\w)(" + _WORD + r"\s+(?:yangi\s+|новый\s+)?)(?=\S*\d)([^\s,;:]{4,})")
# «login / parol: ali / 12345»
_PAIR_RX = re.compile(r"(?i)((?:логин|login)\s*(?:/|и|va|ва)\s*" + _WORD + r"\s*[:=]?\s*\S+\s*[/|]\s*)(\S{3,})")
# «Ваш логин и пароль:» keyingi qatorlarda: login, keyin parol
_LINES_RX = re.compile(r"(?i)((?:логин\w*|login\w*)\s*(?:/|и|va|ва)\s*" + _WORD + r"\s*[:=]?\s*\n[^\n]+\n\s*)(\S{3,})")
# so'zning o'zi — qiymat emas: «parol: yo'q», «пароль: не подходит», «parol: ishlamayapti»
_NOT_VALUE = re.compile(r"(?i)^(?:\+998\d*|998\d{9}|yo.?q|нет|не|ishlama\w*|chiqma\w*|eski|yangi|старый|новый|забыл\w*|unut\w*|kerak|нужен|noto.?g.?ri|неверн\w*|неправильн\w*|xato|•+.*)$")


def mask(text):
    """Matndagi parol qiymati -> «•••»; parol bo'lmasa matn o'zgarmaydi."""
    t = text or ""
    if not t or not re.search(_WORD, t, re.I):
        return t

    def sub(m):
        return m.group(0) if _NOT_VALUE.match(m.group(2)) or re.match(r"(?i)uz[-\s]?\d", m.group(2)) else m.group(1) + MASK
    for rx in (_LINES_RX, _PAIR_RX, _SEP_RX, _BARE_RX):
        t = rx.sub(sub, t)
    return t


def has_secret(text):
    return MASK in (text or "")


def mask_message(msg):
    """Telegram xabari (dict) — matn, izoh va reply qilingan matn niqoblanadi (joyida)."""
    for d in (msg, msg.get("reply_to_message") or {}):
        for k in ("text", "caption"):
            if isinstance(d, dict) and d.get(k):
                d[k] = mask(d[k])
    return msg
