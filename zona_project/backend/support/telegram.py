"""Telegram Bot API klienti (faqat standart kutubxona).

Bloklanmaslik uchun: faqat rasmiy Bot API; har bir chatga yuborish oralig'i ≥ 3 s (daqiqasiga ~20),
umumiy oqim soniyasiga ≤ 25; 429 javobida Telegram aytgan `retry_after` kutiladi.
"""
import io
import json
import logging
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

log = logging.getLogger("support")
API = "https://api.telegram.org"
CHAT_GAP = 1.2       # bitta guruhga ketma-ket xabarlar orasidagi minimal vaqt (s); Telegram: ~20/daq
GLOBAL_GAP = 0.04    # umumiy: soniyasiga ~25 xabar


class TelegramError(Exception):
    def __init__(self, message, code=0, retry_after=0):
        super().__init__(message)
        self.code = code
        self.retry_after = retry_after


EDIT_GAP = 0.45  # bir xabarni tahrirlash oralig'i (animatsiya)


REPLY_KEEP = 3 * 24 * 3600


def remember_reply(chat_id, sent_id, reply_to):
    """Guruhdagi bot xabari qaysi xabarga javob ekani (Message'da saqlanmaydiganlari ham) — 3 kun keshda (AN19 b)."""
    try:
        if sent_id and reply_to and int(chat_id) < 0:
            from django.core.cache import cache
            cache.set(f"tg:re:{chat_id}:{sent_id}", int(reply_to), REPLY_KEEP)
    except Exception:  # noqa: BLE001 — eslab qolish yordamchi: xatosi xabarni to'xtatmasin
        pass


def replied_to(chat_id, message_id):
    try:
        from django.core.cache import cache
        return cache.get(f"tg:re:{chat_id}:{message_id}")
    except Exception:  # noqa: BLE001
        return None


SLOW_MS = 2000  # AN10 (1): Telegram chaqiruvi shundan uzoq bo'lsa — jurnalga (davomiylik, usul, urinish)
# AN40 (4), PM 10.12: getUpdates HTTP chegarasi long-poll + 4 s (8 + 4 = 12 s). 04.12 da + 20 s qilingan edi — o'shanda uzilishlar
# sababi server IPv6 ulanishi edi (AN40 (1)); 09.12 dan Telegram faqat IPv4 (AN40 (2)). Endi «osilgan» so'rov 12 s da uziladi va
# darhol yangisi ochiladi (yangilanishlar yo'qolmaydi: offset tasdiqlanmagan). Long-poll'dan 2 s dan ortiq kech javob — jurnalga
GETUPDATES_SLACK = 4
GETUPDATES_LATE_MS = 2000
# AN40 (3), PM 10.12: guruhga javob (yakuniy tahrir / yuborish) — qisqa muddat va bitta qayta urinish (oldin 12 s × 2–3 urinish,
# 30068 da send 28,7 s). Tahrir takrorlansa zarari yo'q («not modified»); yangi xabar takrorlanishi mumkin — 5 s dan keyin ham.
ANSWER_TIMEOUT = 5
ANSWER_RETRIES = 1
ANSWER_MEDIA_TIMEOUT = 15  # PM 15.12: rasmli javob (fayl bilan editMessageMedia) — oldin 120 s, jurnalga ham yozilmasdi
FRAME_TIMEOUT = 5  # animatsiya kadri: qisqa, qayta urinishsiz (yakuniy javob navbatini band qilmasin)


def _slow(method, t0, attempt, poll=0):
    ms = int((time.monotonic() - t0) * 1000)
    if method == "getUpdates":  # uzun so'rov (long-poll) — o'zi `poll` s kutadi; undan kech kelgan javob — o'lchov uchun
        if ms >= poll * 1000 + GETUPDATES_LATE_MS:
            log.warning("tg getUpdates kech: %d ms (long-poll %d s)", ms, poll)
    elif ms >= SLOW_MS:
        log.warning("tg %s sekin: %d ms (urinish %d)", method, ms, attempt + 1)


class Client:
    # Tarmoq ba'zan "osilib" qoladi (so'rov ketgan, javob kelmaydi): uzoq kutish o'rniga qisqa timeout va tez qayta urinish.
    # Odatda Telegram <1 s da javob beradi; 12 s — ulanish o'lgan degani.
    def __init__(self, token, base=API, timeout=12):
        self.token = token
        self.base = base.rstrip("/")
        self.timeout = timeout
        self._lock = threading.Lock()
        self._last_chat = {}
        self._last_edit = {}
        self._last_any = 0.0
        self._tl = threading.local()

    def last_tries(self):
        """Shu oqimdagi oxirgi chaqiruv nechta urinishda tugadi (AN40 (3): `timing.send_tries`)."""
        return getattr(self._tl, "tries", 0)

    # PM 15.12 (30631: send 37,7 s, jurnalda Telegram yozuvi yo'q): «send» ichida Telegram qancha — shu oqim bo'yicha hisob
    def stats_begin(self):
        self._tl.stats = {}

    def stats_end(self):
        st = getattr(self._tl, "stats", None) or {}
        self._tl.stats = None
        return st

    def _stat(self, key, value):
        st = getattr(self._tl, "stats", None)
        if st is not None:
            st[key] = st.get(key, 0) + int(value)

    # ------------------------------------------------------------ past daraja
    def call(self, method, params=None, timeout=None, retries=2):
        data = json.dumps({k: v for k, v in (params or {}).items() if v is not None}).encode()
        req = urllib.request.Request(f"{self.base}/bot{self.token}/{method}", data=data,
                                     headers={"Content-Type": "application/json"})
        for attempt in range(retries + 1):
            self._tl.tries = attempt + 1
            t0 = time.monotonic()
            try:
                with urllib.request.urlopen(req, timeout=timeout or self.timeout) as r:
                    body = json.loads(r.read().decode("utf-8"))
                _slow(method, t0, attempt, (params or {}).get("timeout") or 0)
            except urllib.error.HTTPError as e:
                try:
                    body = json.loads(e.read().decode("utf-8"))
                except Exception:  # noqa: BLE001
                    body = {"ok": False, "error_code": e.code, "description": str(e)}
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                log.warning("tg %s: %s — %d ms (urinish %d / %d)", method, e, int((time.monotonic() - t0) * 1000), attempt + 1, retries + 1)
                self._stat("net", (time.monotonic() - t0) * 1000)
                self._stat("calls", 1)
                if attempt < retries:
                    time.sleep(0.3 * (attempt + 1))
                    self._stat("wait", 300 * (attempt + 1))
                    continue
                raise TelegramError(f"Tarmoq xatosi: {e}") from e
            if method != "getUpdates":
                self._stat("net", (time.monotonic() - t0) * 1000)
                self._stat("calls", 1)
            if body.get("ok"):
                return body.get("result")
            code = body.get("error_code", 0)
            retry_after = (body.get("parameters") or {}).get("retry_after", 0)
            if code == 429 and attempt < retries:
                pause = min(int(retry_after or 5), 60) + 1
                time.sleep(pause)
                self._stat("wait", pause * 1000)
                continue
            raise TelegramError(body.get("description", "Telegram xatosi"), code, retry_after)
        raise TelegramError("Telegram javob bermadi")

    def _throttle(self, chat_id):
        with self._lock:
            now = time.monotonic()
            slot = max(self._last_any + GLOBAL_GAP, now)  # umumiy oraliq (Telegram limiti) — chatlardan mustaqil
            at = max(self._last_chat.get(chat_id, 0) + CHAT_GAP, slot)
            self._last_chat[chat_id] = at
            self._last_any = slot
        if at > now:
            time.sleep(at - now)
            self._stat("wait", (at - now) * 1000)

    # ------------------------------------------------------------ yuqori daraja
    def get_me(self):
        return self.call("getMe", timeout=15)

    def get_updates(self, offset, timeout=8):
        # qisqa long-poll (8 s); HTTP chegarasi + GETUPDATES_SLACK (AN40 (4): 8 + 4 s)
        return self.call("getUpdates", {"offset": offset, "timeout": timeout,
                                        "allowed_updates": ["message", "edited_message", "callback_query", "message_reaction", "chat_member",
                                                            "my_chat_member"]},
                         timeout=timeout + GETUPDATES_SLACK, retries=0)

    def send(self, chat_id, text, reply_to=None, buttons=None, html=True, timeout=None, retries=2, markup=None):
        """timeout/retries — oraliq xabar uchun qisqa (tarmoq sekin bo'lsa javobni kutib qolmaydi).
        markup — boshqa klaviatura (masalan, shaxsiy chatda «📱 Raqamni yuborish» request_contact tugmasi)."""
        self._throttle(chat_id)
        params = {"chat_id": chat_id, "text": text[:4096], "disable_web_page_preview": True,
                  "parse_mode": "HTML" if html else None}
        if reply_to:
            params["reply_parameters"] = {"message_id": int(reply_to), "allow_sending_without_reply": True}
        if buttons:
            params["reply_markup"] = {"inline_keyboard": buttons}
        elif markup:
            params["reply_markup"] = markup
        r = self.call("sendMessage", params, timeout=timeout, retries=retries)
        remember_reply(chat_id, (r or {}).get("message_id") if isinstance(r, dict) else None, reply_to)
        return r

    def edit_buttons(self, chat_id, message_id, buttons=None):
        try:
            return self.call("editMessageReplyMarkup", {"chat_id": chat_id, "message_id": message_id,
                                                        "reply_markup": {"inline_keyboard": buttons or []}})
        except TelegramError:
            return None

    def answer_callback(self, callback_id, text="", alert=False):
        try:
            return self.call("answerCallbackQuery", {"callback_query_id": callback_id, "text": text[:200],
                                                     "show_alert": alert}, retries=0)
        except TelegramError:
            return None

    def typing(self, chat_id):
        try:
            self.call("sendChatAction", {"chat_id": chat_id, "action": "typing"}, retries=0, timeout=10)
        except TelegramError:
            pass

    def edit_text(self, chat_id, message_id, text, buttons=None, html=True, quiet=False):
        """Xabar matnini almashtirish (oraliq "ko'ryapman…" xabari -> haqiqiy javob). quiet — animatsiya kadri:
        qayta urinilmaydi (limitga tushsa — tashlab ketiladi, yakuniy javobni kechiktirmaydi)."""
        with self._lock:  # tahrirlar o'z oralig'i bilan (yangi xabarlar navbatini band qilmaydi)
            now = time.monotonic()
            at = max(self._last_edit.get((chat_id, message_id), 0) + EDIT_GAP, now)
            self._last_edit[(chat_id, message_id)] = at
        if at > now:
            time.sleep(at - now)
            self._stat("wait", (at - now) * 1000)
        params = {"chat_id": chat_id, "message_id": int(message_id), "text": text[:4096], "disable_web_page_preview": True,
                  "parse_mode": "HTML" if html else None}
        if buttons:
            params["reply_markup"] = {"inline_keyboard": buttons}
        # animatsiya kadri qisqa kutadi: tarmoqda uzoq "osilib" qolib, keyin yakuniy javobni bosib ketmasin;
        # yakuniy tahrir — ANSWER_TIMEOUT × (1 + ANSWER_RETRIES) (AN40 (3)); uzilsa Progress._confirm fonda qayta yozadi
        try:
            return self.call("editMessageText", params, retries=0 if quiet else ANSWER_RETRIES,
                             timeout=FRAME_TIMEOUT if quiet else ANSWER_TIMEOUT)
        except TelegramError as e:
            if "no text in the message" not in str(e):
                raise
        # javob mediali (matn — caption): yig'ish, tuzatish, «xato» belgisi ham shu yerdan o'tadi
        from .answer_media import CAPTION_MAX, plain, visible_len
        cap, mode = text, "HTML" if html else None
        if visible_len(text) > CAPTION_MAX:
            cap, mode = plain(text)[:900] + "…", None
        return self.call("editMessageCaption", {"chat_id": chat_id, "message_id": int(message_id), "caption": cap,
                                                "parse_mode": mode, "reply_markup": params.get("reply_markup")},
                         retries=0 if quiet else ANSWER_RETRIES, timeout=FRAME_TIMEOUT if quiet else ANSWER_TIMEOUT)

    EDIT_KINDS = ("photo", "video", "animation", "document")

    def edit_media(self, chat_id, message_id, item, caption, buttons=None):
        """Matnli xabarga media qo'shish (matn — caption). item: send_media'dagidek. -> (natija, file_id)."""
        media = {"type": item["kind"], "media": item.get("file_id") or "attach://f0", "caption": caption, "parse_mode": "HTML"}
        params = {"chat_id": chat_id, "message_id": int(message_id), "media": media,
                  "reply_markup": {"inline_keyboard": buttons} if buttons else None}
        if item.get("file_id"):  # yakuniy javob — matnli tahrir kabi qisqa (oldin 12 s × 3)
            r = self.call("editMessageMedia", params, timeout=ANSWER_TIMEOUT, retries=ANSWER_RETRIES)
        else:
            if item["kind"] == "document":
                media["disable_content_type_detection"] = True
            r = self.call_multipart("editMessageMedia", params, {"f0": (item.get("name") or "file", item["data"])},
                                    timeout=ANSWER_MEDIA_TIMEOUT)
        return r, (self._file_id(r, item["kind"]) if isinstance(r, dict) else None)

    def send_captioned(self, chat_id, item, caption, reply_to=None, buttons=None):
        """Bitta xabar: media + caption (+ tugmalar). -> (natija, file_id)."""
        method, field = self.SEND.get(item["kind"], self.SEND["document"])
        params = {"chat_id": chat_id, "caption": caption, "parse_mode": "HTML",
                  "reply_parameters": {"message_id": int(reply_to), "allow_sending_without_reply": True} if reply_to else None,
                  "reply_markup": {"inline_keyboard": buttons} if buttons else None}
        self._throttle(chat_id)
        if item.get("file_id"):
            r = self.call(method, {**params, field: item["file_id"]})
        else:
            if item["kind"] == "document":
                params["disable_content_type_detection"] = "true"
            r = self.call_multipart(method, params, {field: (item.get("name") or field, item["data"])})
        return r, self._file_id(r, item["kind"])

    def react(self, chat_id, message_id, emoji="👍"):
        """Xabarga reaksiya (masalan, "rahmat" ga 👍)."""
        return self.call("setMessageReaction", {"chat_id": chat_id, "message_id": int(message_id),
                                                "reaction": [{"type": "emoji", "emoji": emoji}]}, retries=0, timeout=10)

    def delete(self, chat_id, message_id):
        try:
            return self.call("deleteMessage", {"chat_id": chat_id, "message_id": int(message_id)}, retries=0)
        except TelegramError:
            return None

    def copy(self, chat_id, from_chat_id, message_id):
        """Xabarni (rasm/fayl bilan) boshqa chatga nusxalash — forward belgisisiz."""
        self._throttle(chat_id)
        return self.call("copyMessage", {"chat_id": chat_id, "from_chat_id": from_chat_id, "message_id": int(message_id)})

    def send_contact(self, chat_id, phone, first_name, last_name="", vcard="", reply_to=None):
        self._throttle(chat_id)
        params = {"chat_id": chat_id, "phone_number": phone, "first_name": first_name[:64], "last_name": last_name[:64] or None,
                  "vcard": vcard[:2048] or None}
        if reply_to:
            params["reply_parameters"] = {"message_id": int(reply_to), "allow_sending_without_reply": True}
        return self.call("sendContact", params)

    # ------------------------------------------------------------ fayllar (javob biriktirmalari)
    def call_multipart(self, method, fields, files, timeout=120):
        """multipart/form-data: fields — oddiy qiymatlar (dict/list JSON qilinadi), files — {nom: (fayl_nomi, bytes)}."""
        boundary = f"----foydali{uuid.uuid4().hex}"
        body = io.BytesIO()
        for k, v in fields.items():
            if v is None:
                continue
            if isinstance(v, (dict, list)):
                v = json.dumps(v, ensure_ascii=False)
            body.write(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode())
        for k, (fname, data) in files.items():
            body.write(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"; filename=\"{fname}\"\r\n"
                       f"Content-Type: application/octet-stream\r\n\r\n".encode())
            body.write(data)
            body.write(b"\r\n")
        body.write(f"--{boundary}--\r\n".encode())
        req = urllib.request.Request(f"{self.base}/bot{self.token}/{method}", data=body.getvalue(),
                                     headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        t0 = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                res = json.loads(r.read().decode("utf-8"))
            _slow(method, t0, 0)
        except urllib.error.HTTPError as e:
            res = json.loads(e.read().decode("utf-8") or "{}")
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            log.warning("tg %s: %s — %d ms (fayl bilan)", method, e, int((time.monotonic() - t0) * 1000))
            raise TelegramError(f"Tarmoq xatosi: {e}") from e
        finally:
            self._stat("net", (time.monotonic() - t0) * 1000)
            self._stat("calls", 1)
        if not res.get("ok"):
            raise TelegramError(res.get("description", "Telegram xatosi"), res.get("error_code", 0),
                                (res.get("parameters") or {}).get("retry_after", 0))
        return res["result"]

    SEND = {"photo": ("sendPhoto", "photo"), "video": ("sendVideo", "video"), "video_note": ("sendVideoNote", "video_note"),
            "animation": ("sendAnimation", "animation"), "document": ("sendDocument", "document")}

    @staticmethod
    def _file_id(result, kind):
        if kind == "photo":
            return (result.get("photo") or [{}])[-1].get("file_id")
        return (result.get(kind) or result.get("document") or {}).get("file_id")

    def send_media(self, chat_id, items, reply_to=None):
        """items: [{"kind", "name", "data" (bytes, ixtiyoriy), "file_id" (ixtiyoriy)}] -> har biri uchun file_id ro'yxati.

        Bitta fayl — o'z turida; rasm/video ko'p bo'lsa — albom (media group, 10 tadan); hujjatlar alohida."""
        reply = {"message_id": int(reply_to), "allow_sending_without_reply": True} if reply_to else None
        ids = [None] * len(items)
        album = [i for i, it in enumerate(items) if it["kind"] in ("photo", "video")]
        if len(items) > 1 and all(it["kind"] == "document" for it in items):
            album = list(range(len(items)))  # hujjatlar ham bitta ixcham guruhda
        single = [i for i in range(len(items)) if i not in album] if len(album) > 1 else list(range(len(items)))
        if len(album) > 1:
            for start in range(0, len(album), 10):
                chunk = album[start:start + 10]
                media, files = [], {}
                for j, i in enumerate(chunk):
                    it = items[i]
                    ref = it.get("file_id") or f"attach://f{j}"
                    if not it.get("file_id"):
                        files[f"f{j}"] = (it.get("name") or f"f{j}", it["data"])
                    media.append({"type": it["kind"], "media": ref, **({"supports_streaming": True} if it["kind"] == "video" else {})})
                self._throttle(chat_id)
                res = self.call_multipart("sendMediaGroup", {"chat_id": chat_id, "media": media, "reply_parameters": reply}, files)
                for i, r in zip(chunk, res):
                    ids[i] = self._file_id(r, items[i]["kind"])
        for i in single:
            it = items[i]
            method, field = self.SEND.get(it["kind"], self.SEND["document"])
            self._throttle(chat_id)
            extra = {"supports_streaming": True} if it["kind"] == "video" else {}  # to'liq yuklanmasdan ijro boshlanadi
            if it.get("file_id"):
                r = self.call(method, {"chat_id": chat_id, field: it["file_id"], "reply_parameters": reply, **extra})
            else:
                r = self.call_multipart(method, {"chat_id": chat_id, "reply_parameters": reply, **extra},
                                        {field: (it.get("name") or field, it["data"])})
            ids[i] = self._file_id(r, it["kind"])
        return ids

    def last_download(self):
        """Shu oqimdagi oxirgi download o'lchovi (AN59): {"file": getFile ms, "dl": yuklash ms, "tries": urinishlar, "late": muddat o'tdi}."""
        return dict(getattr(self._tl, "dl", None) or {})

    def _get_file(self, file_id, end):
        if end is None:
            return self.call("getFile", {"file_id": file_id}, timeout=8, retries=3)
        for attempt in range(4):  # AN59: umumiy muddat ichida — har urinishga qolgan vaqt
            left = end - time.monotonic()
            if left < 1:
                break
            try:
                return self.call("getFile", {"file_id": file_id}, timeout=min(8, left), retries=0)
            except TelegramError as e:
                if e.code and e.code != 429:
                    raise
                time.sleep(min(0.3 * (attempt + 1), max(0, end - time.monotonic())))
        self._tl.dl["late"] = 1
        raise TelegramError("Faylni yuklab bo'lmadi: muddat tugadi (getFile)")

    def download(self, file_id, max_bytes=8 * 1024 * 1024, deadline=None):
        """Faylni yuklash. Hajm getFile'dan ma'lum — aynan shuncha bayt o'qiladi (server ulanishni yopishini kutmaymiz:
        aks holda Telegram ba'zan 60 soniya ushlab turadi). Qotib qolsa — qisqa kutishdan keyin qayta urinadi.
        deadline (s) — AN59: getFile + yuklash jami shu muddatdan oshmaydi (jonli savol); None — avvalgidek (8 s × 4 + 10 s × 3)."""
        t0 = time.monotonic()
        end = t0 + deadline if deadline else None
        st = self._tl.dl = {"tries": 0}
        info = self._get_file(file_id, end)
        st["file"] = int((time.monotonic() - t0) * 1000)
        size = int(info.get("file_size") or 0)
        if size > max_bytes:
            raise TelegramError("Fayl juda katta")
        url = f"{self.base}/file/bot{self.token}/{urllib.parse.quote(info['file_path'])}"
        last = None
        t1 = time.monotonic()
        try:
            for attempt in range(3):
                left = None if end is None else end - time.monotonic()
                if left is not None and left < 1:
                    st["late"] = 1
                    break
                st["tries"] = attempt + 1
                try:
                    req = urllib.request.Request(url, headers={"Connection": "close"})
                    with urllib.request.urlopen(req, timeout=10 if left is None else min(10, left)) as r:
                        if size:
                            buf = bytearray()
                            while len(buf) < size:
                                chunk = r.read(min(65536, size - len(buf)))
                                if not chunk:
                                    break
                                buf.extend(chunk)
                            if len(buf) >= size:
                                return bytes(buf)
                            raise TimeoutError("fayl to'liq kelmadi")
                        return r.read(max_bytes + 1)[:max_bytes]
                except (urllib.error.URLError, TimeoutError, OSError) as e:
                    last = e
                    time.sleep(0.3 * (attempt + 1) if end is None else min(0.3 * (attempt + 1), max(0, end - time.monotonic())))
        finally:
            st["dl"] = int((time.monotonic() - t1) * 1000)
        raise TelegramError(f"Faylni yuklab bo'lmadi: {'muddat tugadi; ' if st.get('late') else ''}{last or ''}".rstrip("; "))
