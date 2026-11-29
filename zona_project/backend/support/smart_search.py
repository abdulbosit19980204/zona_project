"""Smart qidiruv (frontend smart-search.ts ning server nusxasi): kirill/lotin farqi, apostroflar, katta-kichik harf va so'z
tartibi ahamiyatsiz; so'z boshidan yoki o'rtasidan topiladi, 5+ harfli so'zda bitta harf xatosi kechiriladi."""
import re

CYR = {"а": "a", "б": "b", "в": "v", "г": "g", "ғ": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j", "з": "z", "и": "i",
       "й": "y", "к": "k", "қ": "q", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t",
       "у": "u", "ў": "o", "ф": "f", "х": "x", "ҳ": "h", "ц": "s", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "", "ы": "i",
       "ь": "", "э": "e", "ю": "yu", "я": "ya"}
LAT = {"ş": "sh", "ç": "ch", "ğ": "g", "ḡ": "g", "ō": "o", "ö": "o", "ü": "u", "ı": "i", "ñ": "ng"}
_APOS = re.compile(r"[ʻʼ’‘'`´]")
_NONW = re.compile(r"[^\w]+|_+")


def normalize(s):
    out = "".join(CYR.get(ch, LAT.get(ch, ch)) for ch in (s or "").lower())
    return _NONW.sub(" ", _APOS.sub("", out)).strip()


def _nearly(a, b):
    if abs(len(a) - len(b)) > 1:
        return False
    i = j = diff = 0
    while i < len(a) and j < len(b):
        if a[i] == b[j]:
            i += 1
            j += 1
            continue
        diff += 1
        if diff > 1:
            return False
        if len(a) > len(b):
            i += 1
        elif len(b) > len(a):
            j += 1
        else:
            i += 1
            j += 1
    return diff + (len(a) - i) + (len(b) - j) <= 1


def score(haystack, query):
    """0 — mos emas; kattaroq — yaxshiroq. Har bir so'rov so'zi topilishi shart."""
    q = normalize(query)
    if not q:
        return 1
    h = normalize(haystack)
    tokens = h.split(" ")
    total = 0
    for w in q.split(" "):
        if any(t.startswith(w) for t in tokens):
            total += 3
        elif w in h:
            total += 2
        elif len(w) >= 5 and any(_nearly(t[:len(w) + 1], w) or _nearly(t[:len(w)], w) for t in tokens):
            total += 1
        else:
            return 0
    if h.startswith(q):
        total += 3
    return total
