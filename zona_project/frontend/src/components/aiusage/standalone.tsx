"use client";

import { useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, LogOut, Moon, Sun, UserPlus } from "lucide-react";
import { useTheme } from "next-themes";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { use, useEffect, useState, type FormEvent } from "react";
import { browser } from "react-dom";

import { Brand } from "@/components/layout/sidebar";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { api, errorMessage } from "@/lib/api/client";
import { authApi } from "@/lib/api/endpoints";
import { useAuth } from "@/stores/auth";

import { AiUsageApp } from "./app";
import { useT } from "./i18n";

/* ------------------------------------------------------------------ /my-ai: xodimning o'z qurilmalari */
function TopBar() {
  const t = useT();
  const router = useRouter();
  const qc = useQueryClient();
  const user = useAuth((s) => s.user);
  const { resolvedTheme, setTheme } = useTheme();
  const logout = async () => {
    const r = useAuth.getState().refresh;
    if (r) await authApi.logout(r).catch(() => undefined);
    useAuth.getState().logout();
    qc.clear();
    router.replace("/login");
  };
  return (
    <header className="sticky top-0 z-10 flex h-16 shrink-0 items-center gap-2 border-b bg-background/80 px-4 backdrop-blur">
      <Brand />
      {user && user.role !== "aiusage" && (
        <Button asChild variant="ghost" size="sm" className="ml-2"><Link href="/"><ArrowLeft />{t("Platforma")}</Link></Button>
      )}
      <div className="ml-auto flex items-center gap-1">
        <span className="hidden max-w-56 truncate text-sm text-muted-foreground sm:inline">{user?.full_name}</span>
        <Button variant="ghost" size="icon" aria-label={t("Mavzu")} onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}>{resolvedTheme === "dark" ? <Sun /> : <Moon />}</Button>
        <Button variant="ghost" size="sm" onClick={() => void logout()}><LogOut />{t("Chiqish")}</Button>
      </div>
    </header>
  );
}

export function MyAiRoot() {
  use(browser("JWT localStorage'da saqlanadi"));
  const router = useRouter();
  const ok = useAuth((s) => !!(s.access || s.refresh));
  useEffect(() => {
    if (!ok) router.replace("/login?next=/my-ai");
  }, [ok, router]);
  if (!ok) return <Skeleton className="m-6 h-96" />;
  return (
    <div className="flex h-full flex-col overflow-y-auto">
      <TopBar />
      <AiUsageApp scope="me" />
    </div>
  );
}

/* ------------------------------------------------------------------ /register: xodim o'zi ro'yxatdan o'tadi */
type Errors = Partial<Record<"first_name" | "last_name" | "email" | "telegram" | "password" | "password2" | "detail", string>>;

export function RegisterScreen() {
  use(browser("JWT localStorage'da saqlanadi"));
  const t = useT();
  const router = useRouter();
  const setSession = useAuth((s) => s.setSession);
  const [v, setV] = useState({ first_name: "", last_name: "", email: "", telegram: "", password: "", password2: "" });
  const [err, setErr] = useState<Errors>({});
  const [busy, setBusy] = useState(false);
  const [domains, setDomains] = useState<string[]>([]);
  useEffect(() => {
    api.get<{ domains: string[] }>("aiusage/register/").then((r) => setDomains(r.data.domains)).catch(() => undefined);
  }, []);
  const set = (k: keyof typeof v) => (e: React.ChangeEvent<HTMLInputElement>) => setV((x) => ({ ...x, [k]: e.target.value }));
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (v.password !== v.password2) { setErr({ password2: t("Parollar mos emas.") }); return; }
    setBusy(true);
    setErr({});
    try {
      const r = await api.post("aiusage/register/", { first_name: v.first_name, last_name: v.last_name, email: v.email, telegram: v.telegram, password: v.password });
      setSession(r.data, r.data.user);
      router.replace("/my-ai");
    } catch (ex) {
      const data = (ex as { response?: { data?: Record<string, unknown> } }).response?.data;
      setErr(data && typeof data === "object" ? Object.fromEntries(Object.entries(data).map(([k, x]) => [k, String(Array.isArray(x) ? x.join(" ") : x)])) : { detail: errorMessage(ex) });
    } finally {
      setBusy(false);
    }
  };
  const field = (k: keyof typeof v, label: string, props: React.ComponentProps<typeof Input> = {}) => (
    <Field data-invalid={!!err[k]}>
      <FieldLabel htmlFor={k}>{t(label)}</FieldLabel>
      <Input id={k} value={v[k]} onChange={set(k)} className="h-11 text-base sm:text-sm" {...props} />
      {err[k] && <FieldError>{err[k]}</FieldError>}
    </Field>
  );
  return (
    <div className="canvas-grid grid h-full place-items-center overflow-y-auto p-6">
      <Card className="glass w-full max-w-md gap-6 p-8 shadow-2xl">
        <Brand />
        <div>
          <h1 className="text-xl font-semibold">{t("Ro'yxatdan o'tish")}</h1>
          <p className="mt-1 text-sm text-muted-foreground">{t("Kompyuteringizdagi Claude sarfini ko'rish uchun. Ro'yxatdan o'tgach faqat o'z qurilmalaringiz ko'rinadi; boshqa bo'limlarni administrator ochadi.")}</p>
        </div>
        <form onSubmit={(e) => void submit(e)} noValidate>
          <FieldGroup>
            <div className="grid grid-cols-2 gap-3">
              {field("first_name", "Ism", { autoComplete: "given-name", autoFocus: true })}
              {field("last_name", "Familiya", { autoComplete: "family-name" })}
            </div>
            {field("email", "Korporativ email", { type: "email", autoComplete: "email", placeholder: domains[0] ? `ism@${domains[0]}` : "" })}
            {field("telegram", "Telegram username", { autoComplete: "off", placeholder: "@username" })}
            {field("password", "Parol", { type: "password", autoComplete: "new-password" })}
            {field("password2", "Parolni takrorlang", { type: "password", autoComplete: "new-password" })}
            {err.detail && <FieldError>{err.detail}</FieldError>}
            <Button type="submit" size="lg" disabled={busy}><UserPlus className="size-4" />{busy ? t("Yuborilmoqda…") : t("Ro'yxatdan o'tish")}</Button>
          </FieldGroup>
        </form>
        <p className="text-xs text-muted-foreground">{t("Hisobingiz bormi?")} <Link href="/login?next=/my-ai" className="text-primary underline-offset-4 hover:underline">{t("Kirish")}</Link></p>
      </Card>
    </div>
  );
}
