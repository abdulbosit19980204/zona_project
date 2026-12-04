"""AI provayderlarga yagona interfeys.

- Anthropic Claude: rasmiy `anthropic` SDK (structured output, prompt keshlash, refusal fallback).
- Google Gemini: generateContent REST API.
- OpenAI va OpenAI-mos API'lar (xAI Grok, DeepSeek, Mistral, Groq, OpenRouter, Azure, Ollama, ...):
  /chat/completions. Modelga mos kelmagan parametrlar (temperature, max_tokens nomi, JSON rejimi)
  400 xatosida avtomatik olib tashlanadi.
"""
import json
import re
import threading
import time
from contextlib import contextmanager
import urllib.error
import urllib.request
from dataclasses import dataclass

from .. import conf
from ..crypto import decrypt

PRESETS = {
    "anthropic": {"base_url": "https://api.anthropic.com", "key": True, "effort": True,
                  "models": ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5", "claude-fable-5-2"],
                  "docs": "https://platform.claude.com/settings/keys"},
    "openai": {"base_url": "https://api.openai.com/v1", "key": True, "docs": "https://platform.openai.com/api-keys"},
    "gemini": {"base_url": "https://generativelanguage.googleapis.com/v1beta", "key": True,
               "docs": "https://aistudio.google.com/apikey", "free": True,
               "hint": "Bepul tarif bor. Limitni oshirish uchun boshqa Google akkauntdan 2-kalit bilan yana bitta provayder qo'shing."},
    "xai": {"base_url": "https://api.x.ai/v1", "key": True, "docs": "https://console.x.ai"},
    "deepseek": {"base_url": "https://api.deepseek.com/v1", "key": True, "docs": "https://platform.deepseek.com/api_keys"},
    "mistral": {"base_url": "https://api.mistral.ai/v1", "key": True, "docs": "https://console.mistral.ai/api-keys", "free": True,
                "hint": "Bepul «Experiment» tarifi bor (limit bilan)."},
    "groq": {"base_url": "https://api.groq.com/openai/v1", "key": True, "docs": "https://console.groq.com/keys", "free": True,
             "hint": "Bepul tarif, juda tez (Llama). Zaxira sifatida yaxshi."},
    "openrouter": {"base_url": "https://openrouter.ai/api/v1", "key": True, "docs": "https://openrouter.ai/keys", "free": True,
                   "hint": "Bepul («:free») modellar avtomatik topiladi va zaxiraga qo'shiladi."},
    "cerebras": {"base_url": "https://api.cerebras.ai/v1", "key": True, "docs": "https://cloud.cerebras.ai", "free": True,
                 "hint": "Bepul tarif, juda tez. Modellar avtomatik topiladi."},
    "azure_openai": {"base_url": "https://<resurs>.openai.azure.com/openai/deployments", "key": True,
                     "hint": "Model maydoniga deployment nomini yozing; API versiyani kiriting."},
    "ollama": {"base_url": "http://localhost:11434/v1", "key": False, "hint": "Lokal server, kalit shart emas."},
    "openai_compatible": {"base_url": "", "key": False, "hint": "LM Studio, vLLM va boshqa /chat/completions API."},
}

# Bu modellarda Anthropic server tomonidagi refusal fallback yoqiladi.
CLAUDE_FALLBACK_MODELS = {"claude-fable-5-2", "claude-fable-5-1", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5"}


class AIError(Exception):
    deadline = False  # True — umumiy muddat (deadline) tugadi: model aybdor emas, xato deb yozilmaydi (AN10)


@dataclass
class Result:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0  # input_tokens ichidan provayder keshidan o'qilgani (prompt caching)


def base_url(provider):
    return (provider.base_url or PRESETS.get(provider.kind, {}).get("base_url", "")).rstrip("/")


def api_key(provider):
    return decrypt(provider.api_key_enc)


_LOCAL = threading.local()


@contextmanager
def deadline(seconds, per_call=None):
    """Shu blok ichidagi barcha AI so'rovlari (zanjirdagi zaxira modellar bilan birga) jami `seconds` dan oshmaydi.
    Ichma-ich bo'lsa — qisqasi amal qiladi (bitta savolga ikki marta to'liq muddat bo'lmasin, AN10). per_call — bitta
    modelga urinish chegarasi (jonli rejim: osilgan model butun muddatni yemasin, keyingilari ham sinalsin)."""
    prev, prev_pc = getattr(_LOCAL, "until", None), getattr(_LOCAL, "per_call", None)
    until = time.monotonic() + seconds
    _LOCAL.until = min(until, prev) if prev is not None else until
    _LOCAL.per_call = per_call or prev_pc
    try:
        yield
    finally:
        _LOCAL.until, _LOCAL.per_call = prev, prev_pc


@contextmanager
def track():
    """AN10 (2): shu blokdagi har model urinishi — [model, ms, ok] ro'yxati (Message.timing.d_ai_models uchun)."""
    prev = getattr(_LOCAL, "track", None)
    _LOCAL.track = rows = []
    try:
        yield rows
    finally:
        _LOCAL.track = prev


def note(provider, model, ms, ok):
    rows = getattr(_LOCAL, "track", None)
    if rows is not None:
        rows.append([f"{provider.kind}/{model}", int(ms), bool(ok)])


def time_left():
    """Umumiy muddatdan qolgan soniya yoki None (muddat yo'q)."""
    until = getattr(_LOCAL, "until", None)
    return None if until is None else until - time.monotonic()


def _timeout():
    t = float(conf.get("AI_TIMEOUT"))
    pc = getattr(_LOCAL, "per_call", None)
    if pc:
        t = min(t, float(pc))
    until = getattr(_LOCAL, "until", None)
    if until is None:
        return t
    left = until - time.monotonic()
    if left <= 1:
        e = AIError("Javob muddati tugadi (vaqt tugadi)")
        e.deadline = True
        raise e
    return max(1.0, min(t, left))


# ------------------------------------------------------------------ HTTP
def _http(method, url, headers=None, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json", "User-Agent": "zona-ai/2", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=_timeout()) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        detail = e.read()[:800].decode("utf-8", "replace")
        try:
            j = json.loads(detail)
            err = j.get("error", j)
            detail = err.get("message", detail) if isinstance(err, dict) else str(err)
        except ValueError:
            pass
        raise HTTPFail(e.code, detail) from None
    except urllib.error.URLError as e:
        raise AIError(f"Provayderga ulanib bo'lmadi: {e.reason}") from None
    except TimeoutError:
        raise AIError("Provayder javob bermadi (vaqt tugadi)") from None


class HTTPFail(AIError):
    def __init__(self, status, detail):
        self.status = status
        hint = {401: "API kalit noto'g'ri", 403: "Ruxsat yo'q", 404: "Model yoki manzil topilmadi",
                429: "So'rovlar limiti yoki balans tugagan"}.get(status, f"HTTP {status}")
        super().__init__(f"{hint}: {detail}"[:480])


# ------------------------------------------------------------------ Anthropic
def _anthropic_client(provider):
    try:
        import anthropic
    except ImportError as e:
        raise AIError("anthropic paketi o'rnatilmagan: pip install stargroup-zona[ai]") from e
    live = bool(getattr(_LOCAL, "per_call", None))  # jonli savol: SDK o'zi qayta urinmasin (8 s × 2 = 16 s bo'lardi, AN10)
    return anthropic, anthropic.Anthropic(api_key=api_key(provider) or None, base_url=provider.base_url or None,
                                          timeout=_timeout(), max_retries=0 if live else 1)


def _call_anthropic(provider, model, system, user, schema, max_tokens, effort, temperature):
    anthropic, client = _anthropic_client(provider)
    output_config = {}
    if effort:
        output_config["effort"] = effort
    if schema:
        output_config["format"] = {"type": "json_schema", "schema": schema}
    kwargs = {
        "model": model,
        "max_tokens": max_tokens,
        # tuzilma kamdan-kam o'zgaradi: tizim ko'rsatmasi keshlanadi
        "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        "messages": [{"role": "user", "content": user}],
    }
    if output_config:
        kwargs["output_config"] = output_config
    try:
        if model in CLAUDE_FALLBACK_MODELS:
            resp = client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
        else:
            resp = client.messages.create(**kwargs)
    except anthropic.AuthenticationError:
        raise AIError("Claude: API kalit noto'g'ri") from None
    except anthropic.PermissionDeniedError as e:
        raise AIError(f"Claude: ruxsat yo'q ({e.message})") from None
    except anthropic.NotFoundError:
        raise AIError(f"Claude: '{model}' modeli topilmadi") from None
    except anthropic.RateLimitError:
        raise AIError("Claude: so'rovlar limiti oshdi, birozdan keyin urinib ko'ring") from None
    except anthropic.BadRequestError as e:
        raise AIError(f"Claude: so'rov rad etildi ({e.message})") from None
    except anthropic.APIStatusError as e:
        raise AIError(f"Claude: server xatosi ({e.status_code})") from None
    except anthropic.APIConnectionError:
        raise AIError("Claude: ulanib bo'lmadi") from None
    if resp.stop_reason == "refusal":
        raise AIError("Claude so'rovni bajarishdan bosh tortdi")
    if resp.stop_reason == "max_tokens":
        raise AIError("Javob max_tokens chegarasida uzilib qoldi: limitni oshiring")
    text = "".join(b.text for b in resp.content if b.type == "text")
    u = resp.usage
    cached = getattr(u, "cache_read_input_tokens", 0) or 0
    inp = (u.input_tokens or 0) + cached + (getattr(u, "cache_creation_input_tokens", 0) or 0)
    return Result(text, inp, u.output_tokens or 0, cached)


def _models_anthropic(provider):
    anthropic, client = _anthropic_client(provider)
    try:
        return [m.id for m in client.models.list()]
    except anthropic.AuthenticationError:
        raise AIError("Claude: API kalit noto'g'ri") from None
    except anthropic.APIError as e:
        raise AIError(f"Claude: {getattr(e, 'message', e)}") from None


# ------------------------------------------------------------------ Gemini
GEMINI_THINKING = {None: 0, "low": 0, "medium": 1024, "high": 4096, "xhigh": 8192, "max": 16384}


def _call_gemini(provider, model, system, user, schema, max_tokens, effort, temperature):
    url = f"{base_url(provider)}/models/{model}:generateContent"
    gen = {"maxOutputTokens": max_tokens}
    if temperature is not None:
        gen["temperature"] = temperature
    if schema:
        gen["responseMimeType"] = "application/json"
        gen["responseJsonSchema"] = schema  # tuzilgan javob; eski modellar qo'llamasa — olib tashlanadi
    # "fikrlash" tokenlari maxOutputTokens ichidan ketadi: oddiy ishlarda o'chiriladi, javob kesilib qolmasin
    gen["thinkingConfig"] = {"thinkingBudget": GEMINI_THINKING.get(effort, 1024)}
    body = {"systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}], "generationConfig": gen}
    headers = {"x-goog-api-key": api_key(provider)}
    # model qo'llamagan parametrlarni bosqichma-bosqich olib tashlash
    steps = [lambda g: g.pop("thinkingConfig", None), lambda g: g.pop("responseJsonSchema", None),
             lambda g: (g.pop("responseMimeType", None), g.pop("temperature", None))]
    for i in range(len(steps) + 1):
        try:
            data = _http("POST", url, headers, body)
            break
        except HTTPFail as e:
            if e.status != 400 or i == len(steps):
                raise
            steps[i](gen)
    cands = data.get("candidates") or []
    if not cands:
        reason = (data.get("promptFeedback") or {}).get("blockReason", "bo'sh javob")
        raise AIError(f"Gemini javob bermadi: {reason}")
    if cands[0].get("finishReason") in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST"):
        raise AIError("Gemini xavfsizlik filtri javobni to'xtatdi")
    text = "".join(p.get("text", "") for p in cands[0].get("content", {}).get("parts", []) if not p.get("thought"))
    if cands[0].get("finishReason") == "MAX_TOKENS" and not (schema and _complete_json(text)):
        raise AIError("Javob max_tokens chegarasida uzilib qoldi: AI sozlamalarida limitni oshiring")
    u = data.get("usageMetadata", {})
    return Result(text, u.get("promptTokenCount", 0), u.get("candidatesTokenCount", 0), u.get("cachedContentTokenCount", 0) or 0)


def _models_gemini(provider):
    data = _http("GET", f"{base_url(provider)}/models?pageSize=200", {"x-goog-api-key": api_key(provider)})
    return [m["name"].split("/", 1)[-1] for m in data.get("models", [])
            if "generateContent" in m.get("supportedGenerationMethods", [])]


# ------------------------------------------------------------------ OpenAI-mos
def _oa_headers(provider):
    key = api_key(provider)
    if provider.kind == "azure_openai":
        return {"api-key": key}
    return {"Authorization": f"Bearer {key}"} if key else {}


def _oa_url(provider, model, path="chat/completions"):
    base = base_url(provider)
    if not base:
        raise AIError("Provayder manzili (base URL) kiritilmagan")
    if provider.kind == "azure_openai":
        return f"{base}/{model}/{path}?api-version={provider.api_version or '2024-10-21'}"
    return f"{base}/{path}"


def _call_openai(provider, model, system, user, schema, max_tokens, effort, temperature):
    body = {"model": model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    limit_key = "max_completion_tokens" if provider.kind in ("openai", "azure_openai") else "max_tokens"
    body[limit_key] = max_tokens
    if temperature is not None:
        body["temperature"] = temperature
    if schema:
        body["response_format"] = {"type": "json_object"}
    if effort and provider.kind in ("openai", "azure_openai", "xai", "openrouter"):
        body["reasoning_effort"] = {"xhigh": "high", "max": "high"}.get(effort, effort)
    url, headers = _oa_url(provider, model), _oa_headers(provider)
    # modelga mos kelmagan parametrlarni bosqichma-bosqich olib tashlash
    steps = [
        lambda b: (b.pop("reasoning_effort", None), b.pop("temperature", None)),
        lambda b: b.update({("max_tokens" if limit_key == "max_completion_tokens" else "max_completion_tokens"): b.pop(limit_key)}),
        lambda b: b.pop("response_format", None),
    ]
    for i in range(len(steps) + 1):
        try:
            data = _http("POST", url, headers, body)
            break
        except HTTPFail as e:
            if e.status not in (400, 422) or i == len(steps):
                raise
            steps[i](body)
    choice = (data.get("choices") or [{}])[0]
    if choice.get("finish_reason") == "length":
        raise AIError("Javob max_tokens chegarasida uzilib qoldi: limitni oshiring")
    msg = choice.get("message") or {}
    text = msg.get("content") or ""
    if isinstance(text, list):
        text = "".join(part.get("text", "") for part in text if isinstance(part, dict))
    u = data.get("usage") or {}
    return Result(text, u.get("prompt_tokens", 0), u.get("completion_tokens", 0))


def _models_openai(provider):
    if provider.kind == "azure_openai":
        return []
    data = _http("GET", _oa_url(provider, "", "models"), _oa_headers(provider))
    return sorted(m.get("id") for m in data.get("data", []) if m.get("id"))


# ------------------------------------------------------------------ umumiy
def call(provider, model, system, user, schema=None, max_tokens=4000, effort="", temperature=None):
    if not model:
        raise AIError("Model tanlanmagan")
    if PRESETS.get(provider.kind, {}).get("key") and not api_key(provider):
        raise AIError("API kalit kiritilmagan (yoki SECRET_KEY o'zgargani uchun o'qib bo'lmadi)")
    if schema and provider.kind != "anthropic":
        system += "\n\nJavobni FAQAT shu JSON sxemaga mos yagona JSON obyekt sifatida qaytar:\n" + json.dumps(schema, ensure_ascii=False)
    fn = {"anthropic": _call_anthropic, "gemini": _call_gemini}.get(provider.kind, _call_openai)
    pc = getattr(_LOCAL, "per_call", None)
    if pc:
        # AN10 (PM 03.12 17:30): jonli savolda bitta modelga HAQIQIY umumiy chegara (devor soati) — HTTP o'qish timeout'i javob
        # bo'laklab kelsa yoki SDK qayta ursa umumiy vaqtni cheklamaydi (37 tadan 4 tasi 8,5 s dan oshgan). Vaqt tugasa — xato,
        # zanjirdagi keyingi model yoki odamga uzatish (AI kutilmaydi)
        left = time_left()
        limit = max(1.0, min(float(pc), left - 0.5 if left is not None else float(pc)))
        return _hard_limit(fn, (provider, model, system, user, schema, max_tokens, effort or None, temperature), limit)
    # vaqtinchalik xatolar (limit, server band) — qisqa kutib qayta urinish; bepul tariflarda tez-tez uchraydi
    for attempt, wait in enumerate((1.5, None)):  # bir marta qisqa kutish; keyin zanjirdagi boshqa model
        try:
            return fn(provider, model, system, user, schema, max_tokens, effort or None, temperature)
        except HTTPFail as e:
            if e.status not in RETRY_STATUS or wait is None:
                raise
            time.sleep(wait)


_POOL = None


def _hard_limit(fn, args, seconds):
    """fn(*args) ni alohida oqimda; `seconds` da tugamasa — AIError (oqim o'z HTTP timeout'i bilan tugaydi, natijasi tashlanadi)."""
    global _POOL
    from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
    if _POOL is None:
        _POOL = ThreadPoolExecutor(max_workers=8, thread_name_prefix="ai-live")
    until, pc = getattr(_LOCAL, "until", None), getattr(_LOCAL, "per_call", None)

    def run():
        _LOCAL.until, _LOCAL.per_call = until, pc  # oqimda ham o'sha chegaralar (HTTP timeout, SDK qayta urinmasin)
        try:
            return fn(*args)
        finally:
            _LOCAL.until = _LOCAL.per_call = None

    fut = _POOL.submit(run)
    try:
        return fut.result(timeout=seconds)
    except FutureTimeout:
        raise AIError(f"Model {seconds:.0f} s ichida javob bermadi (jonli chegara)") from None


RETRY_STATUS = {429, 500, 502, 503, 504}


def _complete_json(text):
    try:
        json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", (text or "").strip()))
        return True
    except ValueError:
        return False


def list_models(provider):
    fn = {"anthropic": _models_anthropic, "gemini": _models_gemini}.get(provider.kind, _models_openai)
    return fn(provider)


def check(provider):
    t0 = time.monotonic()
    models = list_models(provider)
    return {"ok": True, "models": models, "latency_ms": int((time.monotonic() - t0) * 1000)}


def parse_json(text):
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except ValueError:
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            try:
                return json.loads(text[start:end + 1])
            except ValueError:
                pass
    raise AIError("Model to'g'ri JSON qaytarmadi")
