"""Modullar: boshqaruv markazidan o'chirish-yoqish (faqat standart kutubxona).

Holat — modules.json (sayt shuni o'qiydi: zona/modules.py). O'chirilganda modulning servislari to'xtatiladi va nazoratchi
ularni qayta ishga tushirmaydi; yoqilganda servislar ishga tushiriladi. Ma'lumot o'chirilmaydi. Har o'zgarish — tarixda.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Modules:
    def __init__(self, config: dict[str, Any], data_dir: Path):
        self.items: list[dict[str, Any]] = [m for m in (config.get("modules") or []) if m.get("key")]
        self.by_key = {m["key"]: m for m in self.items}
        default = data_dir / "modules.json"
        self.path = Path(os.environ.get("CONTROL_MODULES_FILE") or config.get("modules_file") or default)
        self.lock = threading.Lock()

    # ---------- fayl ----------
    def _read(self) -> dict[str, Any]:
        try:
            data = json.loads(self.path.read_text("utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(self.path.parent), prefix=".modules-", suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.chmod(tmp, 0o640)
        os.replace(tmp, self.path)  # atomar: sayt hech qachon yarim faylni o'qimaydi

    # ---------- holat ----------
    def enabled(self, key: str) -> bool:
        return bool(((self._read().get("modules") or {}).get(key) or {}).get("enabled", True))

    def disabled_services(self) -> set[str]:
        data = self._read().get("modules") or {}
        return {s for m in self.items if not (data.get(m["key"]) or {}).get("enabled", True) for s in m.get("services") or []}

    def status(self) -> list[dict[str, Any]]:
        data = self._read()
        mods = data.get("modules") or {}
        out = []
        for m in self.items:
            st = mods.get(m["key"]) or {}
            out.append({"key": m["key"], "label": m.get("label", m["key"]), "description": m.get("description", ""),
                        "services": m.get("services") or [], "core": bool(m.get("core")),
                        "enabled": bool(st.get("enabled", True)), "by": st.get("by", ""), "at": st.get("at")})
        return out

    def history(self) -> list[dict[str, Any]]:
        return list((self._read().get("history") or [])[:50])

    def set(self, key: str, enabled: bool, who: str) -> dict[str, Any]:
        """Holatni yozadi. Servislarni to'xtatish / ishga tushirish — chaqiruvchining ishi (Supervisor)."""
        m = self.by_key.get(key)
        if not m:
            raise KeyError(key)
        if m.get("core") and not enabled:
            raise ValueError("Asosiy modul o'chirilmaydi")
        with self.lock:
            data = self._read()
            mods = data.setdefault("modules", {})
            was = bool((mods.get(key) or {}).get("enabled", True))
            mods[key] = {"enabled": bool(enabled), "by": who[:80], "at": _now()}
            if was != bool(enabled):
                hist = data.setdefault("history", [])
                hist.insert(0, {"key": key, "label": m.get("label", key), "enabled": bool(enabled), "by": who[:80], "at": _now()})
                del hist[200:]
            data["version"] = int(data.get("version") or 0) + 1
            self._write(data)
        return {"key": key, "enabled": bool(enabled), "changed": was != bool(enabled)}
