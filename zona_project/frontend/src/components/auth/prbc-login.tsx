"use client";

/** PRBC orqali kirish / bog'lash: telefon + parol yoki Telegram (PRBC bot tasdig'i, QR). Backend: prbc/login.py.
 *  link=true — panelga kirgan foydalanuvchi o'z PRBC akkauntini bog'laydi (yangi seans ochilmaydi). */
import axios from "axios";
import { KeyRound, RefreshCw, Send } from "lucide-react";
import { useTranslations } from "next-intl";
import { QRCodeSVG } from "qrcode.react";
import { type FormEvent, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Field, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { errorMessage } from "@/lib/api/client";
import { authApi } from "@/lib/api/endpoints";
import type { PrbcLoginResult, PrbcWebStart } from "@/lib/api/types";

type Done = (r: PrbcLoginResult) => void;

/** Backend javobidagi `detail` (code_name kabi xizmat maydonlarisiz). */
function prbcError(e: unknown): string {
  if (axios.isAxiosError(e)) {
    const detail = (e.response?.data as { detail?: unknown } | undefined)?.detail;
    if (typeof detail === "string" && detail) return detail;
  }
  return errorMessage(e);
}

export function PrbcPasswordForm({ link = false, onDone }: { link?: boolean; onDone: Done }) {
  const t = useTranslations("prbcLogin");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!phone.trim() || !password) {
      setError(t("required"));
      return;
    }
    setBusy(true);
    setError("");
    try {
      const r = await authApi.prbcPassword(phone.trim(), password, link);
      setPassword("");
      onDone(r);
    } catch (err) {
      setError(prbcError(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} noValidate>
      <FieldGroup>
        <Field>
          <FieldLabel htmlFor="prbc-phone">{t("phone")}</FieldLabel>
          <Input id="prbc-phone" autoComplete="username" inputMode="tel" placeholder="+998 90 123 45 67"
            value={phone} onChange={(e) => setPhone(e.target.value)} autoFocus={!link} />
        </Field>
        <Field>
          <FieldLabel htmlFor="prbc-password">{t("password")}</FieldLabel>
          <Input id="prbc-password" type="password" autoComplete="current-password"
            value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        {error && <FieldError>{error}</FieldError>}
        <Button type="submit" size={link ? "default" : "lg"} disabled={busy}>
          <KeyRound className="size-4" />{busy ? t("checking") : link ? t("link") : t("submit")}
        </Button>
        <p className="text-xs text-muted-foreground">{t("passwordHint")}</p>
      </FieldGroup>
    </form>
  );
}

type Session = PrbcWebStart & { until: number };

export function PrbcTelegram({ link = false, onDone }: { link?: boolean; onDone: Done }) {
  const t = useTranslations("prbcLogin");
  const [session, setSession] = useState<Session | null>(null);
  const [status, setStatus] = useState<"starting" | "waiting" | "expired" | "error" | "done">("starting");
  const [error, setError] = useState("");
  const [now, setNow] = useState(() => Date.now());
  const done = useRef(onDone);
  useEffect(() => {
    done.current = onDone;
  });

  // attempt — «Qayta boshlash» bosilganda yangi tasdiq boshlanadi
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let alive = true;
    authApi.prbcWebStart().then((s) => {
      if (!alive) return;
      setSession({ ...s, until: Date.now() + s.expires_in * 1000 });
      setError("");
      setStatus("waiting");
    }, (e: unknown) => {
      if (!alive) return;
      setError(prbcError(e));
      setStatus("error");
    });
    return () => {
      alive = false;
    };
  }, [attempt]);

  useEffect(() => {
    if (!session || status !== "waiting") return;
    let alive = true;
    let busy = false;
    const id = window.setInterval(async () => {
      setNow(Date.now());
      if (busy) return;
      busy = true;
      try {
        const r = await authApi.prbcWebPoll(session.ticket, link);
        if (!alive) return;
        if (r.status === "expired") setStatus("expired");
        else if (r.status === "approved" || r.linked) {
          setStatus("done");
          done.current(r);
        }
      } catch (e) {
        if (alive) {
          setError(prbcError(e));
          setStatus("error");
        }
      } finally {
        busy = false;
      }
    }, 2000);
    return () => {
      alive = false;
      window.clearInterval(id);
    };
  }, [session, status, link]);

  const restart = () => {
    setStatus("starting");
    setAttempt((n) => n + 1);
  };
  const left = session ? Math.max(0, Math.round((session.until - now) / 1000)) : 0;

  if (status === "starting") return <p className="py-6 text-center text-sm text-muted-foreground">{t("starting")}</p>;
  if (status === "expired" || status === "error" || !session) {
    return (
      <div className="flex flex-col items-center gap-3 py-4 text-center">
        <p className={status === "error" ? "text-sm text-destructive" : "text-sm text-muted-foreground"}>
          {status === "error" ? error : t("expired")}
        </p>
        <Button variant="outline" onClick={restart}><RefreshCw className="size-4" />{t("restart")}</Button>
      </div>
    );
  }
  return (
    <div className="flex flex-col items-center gap-3 text-center">
      <div className="rounded-lg bg-white p-3">
        <QRCodeSVG value={session.deep_link} size={176} marginSize={0} aria-label={t("qr")} />
      </div>
      <p className="text-sm text-muted-foreground">{t("telegramHint")}</p>
      <Button asChild size={link ? "default" : "lg"} className="w-full">
        <a href={session.deep_link} target="_blank" rel="noopener noreferrer"><Send className="size-4" />{t("openTelegram")}</a>
      </Button>
      <p className="text-xs text-muted-foreground">
        {status === "done" ? t("approved") : t("waiting", { min: Math.floor(left / 60), sec: String(left % 60).padStart(2, "0") })}
      </p>
    </div>
  );
}
