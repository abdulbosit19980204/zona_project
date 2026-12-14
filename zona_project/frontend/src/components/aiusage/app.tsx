"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { diagIssue, type Diag } from "./diag";
import {
  Activity, Apple, Blocks, FileBarChart, Smartphone, ArrowDownRight, ArrowUpRight, BarChart3, CalendarRange, Check, Coins, Copy, Cpu, FolderKanban, Gauge, KeyRound, Laptop,
  LineChart as LineIcon, ListTree, MonitorSmartphone, PencilLine, Plus, RefreshCw, Search, ShieldAlert, Sparkles, Trash2, UserRoundCog, Users, X, Zap,
} from "lucide-react";
import Link from "next/link";
import { useDeferredValue, useMemo, useRef, useState, type ReactNode } from "react";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { toast } from "sonner";

import { CHART, ChartCard, SERIES, axisProps, tooltipStyle } from "@/components/charts/chart-kit";
import { EmptyState, ErrorState, Page, PageHeader, StatCard } from "@/components/common/page";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Skeleton } from "@/components/ui/skeleton";
import { api, errorMessage } from "@/lib/api/client";
import { fmtNum } from "@/lib/format";
import { cn } from "@/lib/utils";
import { useAuth } from "@/stores/auth";

import { AccountHistory } from "./history";
import { LOCALE, useLang, useT, type T } from "./i18n";
import { PeoplePanel, ProfileSheet, type ProfileTarget } from "./profile";

/* ------------------------------------------------------------------ API turlari */
interface Totals { input: number; output: number; cache_write: number; cache_write_1h: number; cache_read: number; requests: number; cost_usd: number;
  active_seconds: number; new_tokens: number; all_tokens: number }
type Mini = Pick<Totals, "new_tokens" | "cache_read" | "requests" | "cost_usd">;
interface UserRef { id: number; full_name: string; email: string; telegram: string; role: string }
interface Week { known: boolean; start?: string; resets_at?: string; used_usd?: number; new_tokens?: number; pct?: number | null;
  pct_source?: "real" | "calibrated" | null; real_pct?: number | null; real_at?: string | null; source?: string; limit_usd?: number | null; other_pct?: number | null; code_pct?: number | null; real_age_h?: number | null; since_real_usd?: number | null;
  runs_out_at?: string | null; before_reset?: boolean; five_pct: number | null; five_resets_at: string | null }
interface DeviceRow { id: number; uuid: string; hostname: string; os_user: string; os: string; platform: string; model: string;
  owner: UserRef | null; pending_owner: UserRef | null; account: { id: number; email: string; organization_name: string } | null; account_seen_at: string | null;
  status: string; agent_version: string; otel: boolean; last_seen_at: string | null; created_at: string; serial?: string; diag?: Diag | null;
  usage: { d1?: Mini; d7?: Mini; d30?: Mini } | null; spark: number[]; last_use: string | null;
  owner_suggest?: UserRef & { why: "account" | "os_user" | "hostname"; via: string } }
interface AccountRow { sub_net?: number | null; sub_gross?: number | null; holder?: UserRef | null; backups?: UserRef[]; used_by?: (UserRef & { cost_usd: number })[]; stage?: "test" | "active" | "closed"; manual?: boolean; usage_breakdown?: { key: string; percent: number | null; of_limit: number | null }[] | null;
  id: number; email: string; account_uuid?: string; organization_name: string; plan?: string; monthly_cost_usd?: string | null; limits: Week; seen?: SeenRow[];
  last_used_at: string | null; tip?: string; mine_week?: Totals }
interface Analytics { from: string; to: string; step: Step; group: Group; metric: Metric; buckets: string[];
  series: (Totals & { key: string | number | null; label: string | number | null; owners?: string[] })[]; data: Record<string, number[]>; total: Totals; prev: Totals;
  heat: Record<"new_tokens" | "requests" | "cost_usd", number[][]> }
interface PlanRow { owner: UserRef | null; weeks: number[]; this_week: number; avg_week: number; peak_week: number; usd_weeks: number[]; peak_usd: number;
  account: { email: string; plan: string; pct: number | null; pct_source: string | null } | null; suggest: string | null; peak_pct_of_plan: number | null }
/** admin — hamma qurilma va akkauntlar; me — xodimning faqat o'z qurilmalari. */
export type Scope = "admin" | "me";
type Step = "hour" | "day" | "week" | "month";
type Group = "none" | "model" | "device" | "account" | "owner" | "project" | "tool";
type Metric = "new_tokens" | "all_tokens" | "input" | "output" | "cache_write" | "cache_read" | "requests" | "cost_usd";

const B = "aiusage/";
const base = (scope: Scope) => (scope === "me" ? `${B}me/` : B);
const LIVE = 30_000;  // agent har 5 daqiqada, telemetriya har daqiqada yuboradi
const PLANS: Record<string, string> = { "": "—", pro: "Pro", max: "Max", ultra: "Ultra", team_standard: "Team Standard", team_premium: "Team Premium", enterprise: "Enterprise", api: "API" };
const USD = (n: number) => `$${fmtNum(n, n < 10 ? 2 : 0)}`;
/** Narx: tiyin bo'lsa — 2 xona. */
const PR = (n: number) => `$${fmtNum(n, Number.isInteger(n) ? 0 : 2)}`;
const shortModel = (m: string) => m.replace(/^claude-/, "").replace(/-\d{8}$/, "");
const METRICS: [Metric, string][] = [["new_tokens", "Yangi token"], ["all_tokens", "Barcha token"], ["input", "Input"], ["output", "Output"],
  ["cache_write", "Kesh yozish"], ["cache_read", "Kesh o'qish"], ["requests", "So'rovlar"], ["cost_usd", "API narxi ($)"]];
const STEPS: [Step, string][] = [["hour", "Soat"], ["day", "Kun"], ["week", "Hafta"], ["month", "Oy"]];
const GROUPS: [Group, string, boolean][] = [["model", "Model", false], ["device", "Qurilma", false], ["account", "Akkaunt", false], ["owner", "Xodim", true],
  ["project", "Loyiha", false], ["tool", "Vosita", false], ["none", "Umumiy", false]];
const PRESETS: [string, string][] = [["24h", "24 soat"], ["7d", "7 kun"], ["30d", "30 kun"], ["90d", "90 kun"], ["week", "Limit haftasi"], ["month", "Shu oy"], ["custom", "Davr"]];
const UZ_DAYS = ["Ya", "Du", "Se", "Ch", "Pa", "Ju", "Sh"];
const WEEK = ["Du", "Se", "Ch", "Pa", "Ju", "Sh", "Ya"];
const p2 = (n: number) => String(n).padStart(2, "0");
const isoDay = (d: Date) => `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}`;
function online(s: string | null) {
  if (!s) return "off";
  const m = (Date.now() - new Date(s).getTime()) / 60000;
  return m < 30 ? "on" : m < 48 * 60 ? "idle" : "off";
}

function useFmt() {
  const t = useT();
  const lang = useLang();
  const M = (n: number) => (n >= 1e9 ? `${fmtNum(n / 1e9, 2)} ${t("mlrd")}` : n >= 1e6 ? `${fmtNum(n / 1e6, 1)} ${t("mln")}` : n >= 1e3 ? `${fmtNum(n / 1e3, 1)} ${t("ming")}` : fmtNum(n));
  const when = (s: string | null | undefined) => {
    if (!s) return "—";
    const d = new Date(s);
    if (lang !== "uz") return d.toLocaleString(LOCALE[lang], { weekday: "short", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
    return `${UZ_DAYS[d.getDay()]} ${p2(d.getDate())}.${p2(d.getMonth() + 1)} ${p2(d.getHours())}:${p2(d.getMinutes())}`;  // brauzerda o'zbekcha kun nomlari yo'q
  };
  const ago = (s: string | null | undefined) => {
    if (!s) return "—";
    const m = Math.round((Date.now() - new Date(s).getTime()) / 60000);
    if (m < 1) return t("hozir");
    if (m < 60) return t("{n} daq oldin", { n: m });
    if (m < 48 * 60) return t("{n} soat oldin", { n: Math.round(m / 60) });
    return when(s);
  };
  const val = (metric: Metric, v: number) => (metric === "cost_usd" ? USD(v) : metric === "requests" ? fmtNum(v) : M(v));
  return { t, M, when, ago, val, lang };
}

/** «Nimaga sarflanyapti» — har tur nima ekani (egasi 09.12: «Oddiy suhbat — o'zi nimalar kiradi?»). Agent log yozuvidan aniqlaydi. */
const TOOL_HINTS: [string, string, string][] = [
  ["chat", "Oddiy suhbat", "Claude Code'ning asosiy oynasidagi ish: sizning so'rovingiz va Claude javobi, shu jumladan u o'zi ishlatadigan ichki vositalar — fayl o'qish / yozish, buyruq (terminal) ishga tushirish, kod qidirish, veb qidiruv. Terminal, VS Code va Claude desktop ilovasidagi «Code» — hammasi shu. claude.ai saytidagi chat bu yerga kirmaydi (qurilmada logi yo'q)."],
  ["subagent", "Subagentlar", "Claude ishni bo'lib, alohida yordamchi agentlarga bergan qismi (Agent / Task vositasi): masalan katta kod bazasini qidirish, parallel tekshiruv, uzun tahlil. Asosiy suhbatdan alohida hisoblanadi."],
  ["skill", "Skill", "Skill — tayyor yo'riqnoma paketi (masalan hujjat, Excel, PDF bilan ishlash): shu skill ishga tushgan javoblar sarfi."],
  ["mcp", "MCP", "MCP — tashqi xizmatga ulanish (masalan PRBC, Google Drive, Slack): shu ulanish vositalari chaqirilgan javoblar sarfi."],
  ["plugin", "Plugin", "Plugin — Claude Code'ga o'rnatilgan qo'shimcha (o'z skill / agent / buyruqlari bilan): shu plugin ishlatgan javoblar sarfi."],
];
function toolHint(key: string | number | null, t: T) {
  const k = String(key ?? "");
  const h = TOOL_HINTS.find(([id]) => k === id || k.startsWith(`${id}:`));
  return h ? t(h[2]) : "";
}

function seriesLabel(group: Group, key: string | number | null, label: string | number | null, t: T) {
  if (key === "__other") return t("Boshqalar");
  if (key === null || key === "") return group === "owner" ? t("Egasi biriktirilmagan") : t("(noma'lum)");
  if (group === "model") return shortModel(String(key));
  if (group === "none") return t("Jami");
  if (group === "project" || group === "tool") {
    const k = String(key);
    if (k === "chat") return t("Oddiy suhbat");
    if (k === "subagent") return t("Subagentlar");
    if (k.startsWith("(")) return t(k);
    const [kind, ...rest] = k.split(":");
    const name = rest.join(":");
    if (kind === "skill") return `Skill · ${name}`;
    if (kind === "mcp") return `MCP · ${/^[0-9a-f-]{36}$/.test(name) ? `${name.slice(0, 8)}…` : name}`;
    if (kind === "plugin") return `Plugin · ${name}`;
    return k;
  }
  return String(label ?? key);
}

function Seg<V extends string>({ value, onChange, items, t }: { value: V; onChange: (v: V) => void; items: [V, string][]; t: T }) {
  return (
    <div className="flex flex-wrap rounded-lg border bg-background p-0.5">
      {items.map(([k, l]) => (
        <button key={k} type="button" onClick={() => onChange(k)}
          className={cn("h-7 rounded-md px-2.5 text-xs font-medium transition-colors", value === k ? "bg-primary text-primary-foreground shadow-sm" : "text-muted-foreground hover:text-foreground")}>{t(l)}</button>
      ))}
    </div>
  );
}

function Sel({ value, onChange, children, label }: { value: string; onChange: (v: string) => void; children: React.ReactNode; label: string }) {
  return <select aria-label={label} className="h-8 max-w-52 rounded-lg border bg-background px-2 text-xs" value={value} onChange={(e) => onChange(e.target.value)}>{children}</select>;
}

/* ------------------------------------------------------------------ qurilmani ulash */
function EnrollDialog({ open, onOpenChange, scope, mine }: { open: boolean; onOpenChange: (v: boolean) => void; scope: Scope; mine: DeviceRow[] }) {
  const t = useT();
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const dq = useDeferredValue(q);
  const [owner, setOwner] = useState<UserRef | null>(null);
  const [res, setRes] = useState<{ code: string; expires_at: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const users = useQuery({ queryKey: ["aiu", "users", dq], queryFn: async () => (await api.get<UserRef[]>(`${B}users/?q=${encodeURIComponent(dq)}`)).data, enabled: open && !res && scope === "admin" });
  const origin = typeof window !== "undefined" ? window.location.origin : "";
  const win = res ? `& ([scriptblock]::Create((irm ${origin}/api/aiusage/install.ps1))) -Code ${res.code}` : "";
  const mac = res ? `curl -fsSL ${origin}/api/aiusage/install.sh | bash -s -- ${res.code}` : "";
  const active = mine.filter((d) => d.status === "active");
  const make = async () => {
    setBusy(true);
    try {
      setRes((await api.post(`${base(scope)}enroll-codes/`, scope === "admin" ? { owner: owner?.id ?? null } : {})).data);
      void qc.invalidateQueries({ queryKey: ["aiu"] });
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const close = (v: boolean) => {
    if (!v) { setRes(null); setOwner(null); setQ(""); }
    onOpenChange(v);
  };
  const copy = (s: string) => { void navigator.clipboard?.writeText(s); toast.success(t("Nusxa olindi")); };
  return (
    <Dialog open={open} onOpenChange={close}>
      <DialogContent className="max-h-[92dvh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{t("Qurilmani ulash")}</DialogTitle>
          <DialogDescription>{t(scope === "admin" ? "Qurilma egasini tanlang — kod va bitta buyruq chiqadi." : "Kod va bitta buyruq chiqadi.")} {t("Buyruqni o'sha kompyuterda ishga tushiring: qurilmani ro'yxatdan o'tkazadi va darhol oxirgi 30 kunlik sarfni yuboradi.")}</DialogDescription>
        </DialogHeader>
        {!res && scope === "me" && active.length > 0 && (
          <div className="flex gap-2 rounded-lg border border-success/30 bg-success/10 p-3 text-xs">
            <Check className="mt-0.5 size-4 shrink-0 text-success" />
            <div>{t("Sizda ulangan qurilma bor: {d}. Shu kompyuterni qayta qo'shish shart emas — agent o'zi yangilanadi.", { d: active.map((d) => d.hostname).join(", ") })} {t("Faqat boshqa kompyuter uchun kod oling. Bir kompyuter ikki marta qo'shilmaydi.")}</div>
          </div>
        )}
        {!res ? (
          scope === "admin" ? (
            <div className="grid gap-3">
              <div className="relative"><Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
                <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("Xodim: ism, email yoki Telegram")} className="h-11 pl-9 text-base sm:text-sm" /></div>
              <div className="max-h-64 overflow-y-auto rounded-lg border">
                {users.data?.map((u) => (
                  <button key={u.id} type="button" onClick={() => setOwner(owner?.id === u.id ? null : u)}
                    className={cn("flex w-full flex-col items-start border-b px-3 py-2.5 text-left last:border-0 hover:bg-muted", owner?.id === u.id && "bg-primary/10")}>
                    <span className="text-sm font-medium">{u.full_name}</span>
                    <span className="text-xs text-muted-foreground">{[u.email, u.telegram && `@${u.telegram}`].filter(Boolean).join(" · ")}</span>
                  </button>
                ))}
                {users.data?.length === 0 && <div className="p-4 text-center text-sm text-muted-foreground">{t("Topilmadi. Xodim saytda o'zi ro'yxatdan o'tishi mumkin: /register")}</div>}
              </div>
              <p className="text-xs text-muted-foreground">{t("Egasini keyin ham biriktirish mumkin. Kod 24 soat amal qiladi va bir marta ishlaydi.")}</p>
            </div>
          ) : <p className="text-sm text-muted-foreground">{t("Kod 24 soat amal qiladi va bir marta ishlaydi. Qurilma sizning hisobingizga bog'lanadi.")}</p>
        ) : (
          <div className="grid gap-4">
            <div className="rounded-xl bg-muted p-4 text-center"><div className="text-xs text-muted-foreground">{t("Kod (24 soat)")}</div><div className="mt-1 font-mono text-3xl font-semibold tracking-widest">{res.code}</div></div>
            {([["Windows — PowerShell'da", win, MonitorSmartphone], ["Mac — Terminal'da", mac, Apple]] as const).map(([label, cmd, I]) => (
              <div key={label} className="grid gap-1.5">
                <div className="flex items-center gap-2 text-sm font-medium"><I className="size-4" />{t(label)}</div>
                <div className="flex items-start gap-2 rounded-lg border bg-card p-3">
                  <code className="min-w-0 flex-1 break-all font-mono text-xs leading-relaxed">{cmd}</code>
                  <Button type="button" variant="outline" size="sm" onClick={() => copy(cmd)}><Copy />{t("Nusxa")}</Button>
                </div>
              </div>
            ))}
            <ul className="grid gap-1 text-xs text-muted-foreground">
              <li>• {t("Administrator huquqi kerak emas. Python o'rnatish kerak emas.")}</li>
              <li>• {t("Kompyuter avval ulangan bo'lsa — yangi qurilma qo'shilmaydi, mavjud yozuv yangilanadi. Boshqa xodim nomida bo'lsa — egasini almashtirish taklifi chiqadi.")}</li>
              <li>• {t("Faqat token sonlari, loyiha papkasi nomi va Claude akkaunti (email) yuboriladi: suhbat matni, fayllar va parollar o'qilmaydi.")}</li>
            </ul>
          </div>
        )}
        <DialogFooter>
          {!res ? <Button className="h-11" disabled={busy} onClick={() => void make()}><KeyRound />{t("Kod yaratish")}</Button> : <Button className="h-11" onClick={() => close(false)}>{t("Tayyor")}</Button>}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/* ------------------------------------------------------------------ akkaunt limiti: faqat haqiqiy foiz */
function Meter({ pct, tone }: { pct: number | null | undefined; tone?: string }) {
  const v = pct ?? 0;
  return (
    <div className="h-2.5 overflow-hidden rounded-full bg-muted">
      <div className={cn("h-full rounded-full transition-[width] duration-500", tone ?? (pct == null ? "bg-muted-foreground/30" : v >= 90 ? "bg-destructive" : v >= 70 ? "bg-warning" : "bg-primary"))} style={{ width: `${Math.min(100, v)}%` }} />
    </div>
  );
}

function nextMonday3() {
  const d = new Date();
  d.setDate(d.getDate() + ((8 - d.getDay()) % 7 || 7));
  d.setHours(3, 0, 0, 0);
  return d;
}
const localInput = (d: Date) => `${isoDay(d)}T${p2(d.getHours())}:${p2(d.getMinutes())}`;

function ManualLimit({ a, onSave }: { a: AccountRow; onSave: (body: object) => Promise<void> }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [pct, setPct] = useState("");
  const [at, setAt] = useState(() => localInput(a.limits.resets_at ? new Date(a.limits.resets_at) : nextMonday3()));
  const [sh, setSh] = useState<Record<string, string>>({ claude_code: "", chat: "", cowork: "", other: "" });
  const shSum = Object.values(sh).reduce((x, v) => x + (Number(v) || 0), 0);
  const shOn = Object.values(sh).some((v) => v !== "");
  const shBad = shOn && (shSum < 95 || shSum > 105);
  if (!open) return <Button variant="outline" size="sm" className="h-7 text-xs" onClick={() => setOpen(true)}><PencilLine className="size-3.5" />{t("claude.ai dagi foizni kiritish")}</Button>;
  return (
    <div className="grid gap-2 rounded-lg border bg-muted/40 p-3">
      <p className="text-xs text-muted-foreground">{t("claude.ai → Settings → Usage: «This week N%» va «Resets …». Limit shu akkauntning haqiqiy foizidan hisoblanadi.")}</p>
      <div className="flex flex-wrap items-center gap-2">
        <Input type="number" min={0} max={100} step="0.1" value={pct} onChange={(e) => setPct(e.target.value)} placeholder="84" className="h-8 w-20 text-xs" aria-label={t("Foiz")} />
        <span className="text-xs">%</span>
        <Input type="datetime-local" value={at} onChange={(e) => setAt(e.target.value)} className="h-8 w-48 text-xs" aria-label={t("Yangilanadi")} />
        <Button size="sm" className="h-8" disabled={!pct || shBad} onClick={() => void onSave({ real_week_pct: Number(pct), real_week_resets_at: new Date(at).toISOString(), ...(shOn ? { real_shares: Object.fromEntries(Object.entries(sh).map(([k, v]) => [k, Number(v) || 0])) } : {}) }).then(() => setOpen(false))}>{t("Saqlash")}</Button>
        <Button size="sm" variant="ghost" className="h-8" onClick={() => setOpen(false)}><X /></Button>
      </div>
      <p className="text-xs text-muted-foreground">{t("«This week's usage by product» ulushlari (ixtiyoriy, yig'indisi 100%) — limit faqat qurilmalardagi Claude Code qismidan hisoblanadi:")}</p>
      <div className="flex flex-wrap items-center gap-2">
        {([["claude_code", "Claude Code"], ["chat", "Chats"], ["cowork", "Cowork"], ["other", "Other"]] as const).map(([k, l]) => (
          <label key={k} className="flex items-center gap-1 text-xs">{l}
            <Input type="number" min={0} max={100} step="1" value={sh[k]} onChange={(e) => setSh((o) => ({ ...o, [k]: e.target.value }))} className="h-8 w-16 text-xs" />%</label>))}
        {shBad && <span className="text-xs text-destructive">{t("Yig'indi {n}% — 100% bo'lishi kerak", { n: fmtNum(shSum) })}</span>}
      </div>
    </div>
  );
}

/** Foydalanuvchini qidirib tanlash (akkaunt kimga berilgani). */
function UserPick({ value, onPick, label }: { value: UserRef | null | undefined; onPick: (u: UserRef | null) => void; label: string }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const dq = useDeferredValue(q);
  const users = useQuery({ queryKey: ["aiu", "users", dq], queryFn: async () => (await api.get<UserRef[]>(`${B}users/?q=${encodeURIComponent(dq)}`)).data, enabled: open });
  return (
    <Popover open={open} onOpenChange={(v) => { setOpen(v); if (!v) setQ(""); }}>
      <PopoverTrigger asChild><button type="button" className="text-left text-xs text-primary hover:underline">{value ? value.full_name : t(label)}</button></PopoverTrigger>
      <PopoverContent align="start" className="w-80">
        <Input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("Ism, email yoki Telegram")} className="h-8 text-xs" />
        <div className="max-h-64 overflow-y-auto">
          {(users.data ?? []).map((u) => (
            <button key={u.id} type="button" onClick={() => { onPick(u); setOpen(false); }} className={cn("flex w-full flex-col rounded-md px-2 py-1.5 text-left hover:bg-muted", value?.id === u.id && "bg-muted")}>
              <span className="text-sm">{u.full_name}</span><span className="text-[11px] text-muted-foreground">{[u.email, u.telegram && `@${u.telegram}`].filter(Boolean).join(" · ")}</span>
            </button>))}
        </div>
        {value && <Button size="sm" variant="ghost" className="text-destructive" onClick={() => { onPick(null); setOpen(false); }}><X />{t("Olib tashlash")}</Button>}
      </PopoverContent>
    </Popover>
  );
}

const STAGES: Record<string, string> = { test: "Sinovda", active: "Faol", closed: "Yopilgan" };

/** Akkauntni qo'lda ro'yxatdan o'tkazish: xodimga berishdan oldin sinab ko'rish uchun. Agent shu emaildagi akkauntni ko'rsa — shu yozuvga qo'shiladi. */
function AddAccount({ open, onOpenChange }: { open: boolean; onOpenChange: (v: boolean) => void }) {
  const t = useT();
  const qc = useQueryClient();
  const [f, setF] = useState({ email: "", plan: "", monthly_cost_usd: "", stage: "test", note: "" });
  const [holder, setHolder] = useState<UserRef | null>(null);
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    try {
      await api.post(`${B}accounts/`, { ...f, monthly_cost_usd: f.monthly_cost_usd || null, holder: holder?.id ?? null });
      toast.success(t("Akkaunt qo'shildi"));
      void qc.invalidateQueries({ queryKey: ["aiu"] });
      onOpenChange(false);
      setF({ email: "", plan: "", monthly_cost_usd: "", stage: "test", note: "" }); setHolder(null);
    } catch (e) { toast.error(errorMessage(e)); } finally { setBusy(false); }
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader><DialogTitle>{t("Claude akkauntini qo'shish")}</DialogTitle>
          <DialogDescription>{t("Akkauntni xodimga berishdan oldin ro'yxatga oling va o'zingiz sinab ko'ring. Shu akkaunt bilan Claude Code ishlatilgan qurilmadagi agent sarfni avtomatik shu yozuvga yozadi.")}</DialogDescription></DialogHeader>
        <div className="grid gap-3">
          <Input placeholder="name@example.com" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} />
          <div className="grid grid-cols-2 gap-2">
            <select aria-label={t("Tarif")} className="h-9 rounded-lg border bg-background px-2 text-sm" value={f.plan} onChange={(e) => setF({ ...f, plan: e.target.value })}>
              {Object.entries(PLANS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
            <Input placeholder={t("$/oy")} value={f.monthly_cost_usd} onChange={(e) => setF({ ...f, monthly_cost_usd: e.target.value })} />
          </div>
          <Seg value={f.stage} onChange={(v) => setF({ ...f, stage: v })} t={t} items={[["test", "Sinovda"], ["active", "Faol"]]} />
          <div className="flex items-center gap-2 text-sm"><span className="text-muted-foreground">{t("Kimga berilgan")}:</span><UserPick value={holder} onPick={setHolder} label="tanlash (ixtiyoriy)" /></div>
          <Input placeholder={t("Izoh")} value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} />
        </div>
        <DialogFooter><Button onClick={() => void save()} disabled={busy || !f.email.includes("@")}><Plus />{t("Qo'shish")}</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/** Akkaunt qayerda ko'ringan (egasi 14.12): qaysi qurilma, Windows / Mac foydalanuvchisi, egasi, manba, IP — qachondan qachongacha. */
interface SeenRow {
  device: { id: number; hostname: string; os_user: string; platform: string }; owner: string | null; source: string; ip: string | null;
  first_at: string; last_at: string; count: number;
}
const SEEN_SRC: Record<string, string> = { cli: "Claude Code", desktop: "Desktop ilova", plan: "Desktop foizi", history: "Almashish tarixi", log: "Claude Code logi" };

function SeenList({ rows }: { rows: SeenRow[] }) {
  const { t, ago } = useFmt();
  if (!rows.length) return <p className="text-muted-foreground">{t("Hali hech bir qurilmada ko'rinmagan")}</p>;
  return (
    <div className="grid gap-1">{rows.map((r, i) => (
      <div key={i} className="flex flex-wrap items-baseline gap-x-2 rounded-md bg-background/60 px-2 py-1">
        <span className="font-medium">{r.device.hostname} / {r.device.os_user}</span>
        <span className="text-muted-foreground">{r.owner ?? t("egasi yo'q")}</span>
        <Badge variant="outline" className="h-5 px-1.5 text-[10px] font-normal">{t(SEEN_SRC[r.source] ?? r.source)}</Badge>
        {r.ip && <span className="font-mono text-[11px] text-muted-foreground">IP {r.ip}</span>}
        <span className="ml-auto text-[11px] text-muted-foreground">{t("birinchi {a} · oxirgi {b}", { a: ago(r.first_at), b: ago(r.last_at) })}</span>
      </div>))}
    </div>
  );
}

/** Desktop ilovadan faqat uuid bilan kelgan akkaunt (email noma'lum) — qayerda ko'ringani ko'rsatiladi; administrator ro'yxatdagi yozuvni
 *  tanlaydi yoki emailni o'zi yozadi. */
function MergeUnknown({ a, all }: { a: AccountRow; all: AccountRow[] }) {
  const { t } = useFmt();
  const qc = useQueryClient();
  const [into, setInto] = useState("");
  const [email, setEmail] = useState("");
  const options = all.filter((x) => x.id !== a.id && !x.email.startsWith("uuid:") && !x.account_uuid);
  const run = async () => {
    const target = options.find((x) => String(x.id) === into);
    const name = target?.email ?? email.trim().toLowerCase();
    if (!name || !window.confirm(t("Bu akkaunt {e} deb belgilansinmi? Sarf, tarix va foiz o'sha yozuvga o'tadi.", { e: name }))) return;
    try { await api.post(`${B}accounts/${a.id}/merge/`, target ? { into: target.id } : { email: name }); void qc.invalidateQueries({ queryKey: ["aiu"] }); toast.success(t("Saqlandi")); } catch (e) { toast.error(errorMessage(e)); }
  };
  return (
    <div className="rounded-lg border border-warning/40 bg-warning/5 p-2.5 text-xs">
      <p className="mb-1.5">{t("Email noma'lum — akkaunt Claude desktop ilovasidan faqat id bilan keldi. Qayerda ko'ringanga qarab, qaysi akkaunt ekanini tanlang yoki emailini yozing:")}</p>
      <div className="mb-2"><SeenList rows={a.seen ?? []} /></div>
      <div className="flex flex-wrap items-center gap-1.5">
        <select value={into} onChange={(e) => { setInto(e.target.value); setEmail(""); }} className="h-8 min-w-48 rounded-md border bg-background px-2" aria-label={t("Akkaunt")}>
          <option value="">{t("tanlang…")}</option>
          {options.map((x) => <option key={x.id} value={x.id}>{x.email}{x.plan ? ` · ${PLANS[x.plan] ?? x.plan}` : ""}</option>)}
        </select>
        <span className="text-muted-foreground">{t("yoki")}</span>
        <Input value={email} onChange={(e) => { setEmail(e.target.value); setInto(""); }} placeholder="ism@stargroup.uz" className="h-8 w-52 text-xs" aria-label="Email" />
        <Button size="sm" variant="outline" disabled={!into && !/^\S+@\S+\.\S+$/.test(email.trim())} onClick={() => void run()}>{t("Birlashtirish")}</Button>
      </div>
    </div>
  );
}

function AccountCard({ a, admin, onPatch, all }: { a: AccountRow; admin: boolean; onPatch: (id: number, body: object) => Promise<void>; all?: AccountRow[] }) {
  const { t, M, when, ago } = useFmt();
  const qc = useQueryClient();
  const onDelete = async (x: AccountRow) => {
    if (!window.confirm(t("{e} ro'yxatdan o'chirilsinmi? (sarf tarixi yo'q)", { e: x.email }))) return;
    try { await api.delete(`${B}accounts/${x.id}/`); void qc.invalidateQueries({ queryKey: ["aiu"] }); } catch (e) { toast.error(errorMessage(e)); }
  };
  const w = a.limits;
  const src = w.pct_source === "real" ? t("haqiqiy · {t}", { t: ago(w.real_at) }) : w.pct_source === "calibrated" ? t("hisoblangan · haqiqiy {p}% ({t}) dan", { p: fmtNum(w.real_pct ?? 0), t: ago(w.real_at) }) : "";
  return (
    <Card className="gap-4 p-5">
      {admin && a.email.startsWith("uuid:") && <MergeUnknown a={a} all={all ?? []} />}
      <div className="flex flex-wrap items-start gap-3">
        <div className="grid size-10 shrink-0 place-items-center rounded-xl bg-primary/10 text-primary"><Gauge className="size-5" /></div>
        <div className="min-w-0 flex-1 basis-48">
          <div className="truncate font-semibold" title={a.email}>{a.email}</div>
          <div className="truncate text-xs text-muted-foreground">{[a.plan && PLANS[a.plan], a.sub_gross != null && t("{p}/oy NDS bilan", { p: PR(a.sub_gross) }), a.organization_name, t("oxirgi faollik {t}", { t: ago(a.last_used_at) })].filter(Boolean).join(" · ")}</div>
          <div className="mt-1 flex flex-wrap items-center gap-1.5 text-xs">
            {a.stage && a.stage !== "active" && <Badge variant="outline" className={cn(a.stage === "test" ? "border-warning/50 text-warning" : "text-muted-foreground")}>{t(STAGES[a.stage])}</Badge>}
            {admin ? <><span className="text-muted-foreground">{t("Kimga berilgan")}:</span><UserPick value={a.holder} onPick={(u) => void onPatch(a.id, { holder: u?.id ?? null })} label="biriktirish" /></>
              : a.holder && <span className="text-muted-foreground">{t("Kimga berilgan")}: {a.holder.full_name}</span>}
          </div>
          {(admin || !!a.backups?.length) && <div className="mt-1 flex flex-wrap items-center gap-1.5 text-xs">
            <span className="text-muted-foreground" title={t("Asosiy egasi bo'lmaganda shu akkauntni almashtirib ishlatadiganlar — bitta tarif, bitta haftalik limit")}>{t("Zaxira")}:</span>
            {(a.backups ?? []).map((u) => <Badge key={u.id} variant="outline" className="gap-1 font-normal">{u.full_name}
              {admin && <button type="button" aria-label={t("Olib tashlash")} onClick={() => void onPatch(a.id, { backups: (a.backups ?? []).filter((x) => x.id !== u.id).map((x) => x.id) })}><X className="size-3" /></button>}</Badge>)}
            {admin && <UserPick value={null} onPick={(u) => { if (u) void onPatch(a.id, { backups: [...(a.backups ?? []).map((x) => x.id), u.id] }); }} label="+ qo'shish" />}
          </div>}
          {!!a.used_by?.length && <div className="mt-1 text-xs text-muted-foreground">{t("30 kunda ishlatganlar")}: {a.used_by.map((u) => `${u.full_name} (${USD(u.cost_usd)})`).join(", ")}</div>}
          {admin && !a.email.startsWith("uuid:") && !!a.seen?.length && <details className="mt-1 text-xs">
            <summary className="cursor-pointer text-muted-foreground">{t("Qayerda ishlatilgan ({n})", { n: a.seen.length })}</summary>
            <div className="mt-1"><SeenList rows={a.seen} /></div>
          </details>}
        </div>
        {admin && <div className="flex gap-1.5">
          <select aria-label={t("Tarif")} className="h-8 rounded-lg border bg-background px-2 text-xs" value={a.plan ?? ""} onChange={(e) => void onPatch(a.id, { plan: e.target.value })}>
            {Object.entries(PLANS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
          <Input aria-label={t("Oylik narx, $")} title={t("Bo'sh — tarif narxi (katalog). NDS alohida qo'shiladi.")} className="h-8 w-20 text-xs" placeholder={a.sub_net != null ? `$${fmtNum(a.sub_net)}` : t("$/oy")} defaultValue={a.monthly_cost_usd ?? ""}
            onBlur={(e) => { if (e.target.value !== (a.monthly_cost_usd ?? "")) void onPatch(a.id, { monthly_cost_usd: e.target.value || null }); }} />
          <select aria-label={t("Holat")} className="h-8 rounded-lg border bg-background px-2 text-xs" value={a.stage ?? "active"} onChange={(e) => void onPatch(a.id, { stage: e.target.value })}>
            {Object.entries(STAGES).map(([k, v]) => <option key={k} value={k}>{t(v)}</option>)}</select>
        </div>}
      </div>
      {w.known ? (
        <div className="grid gap-1.5">
          <div className="flex items-baseline justify-between gap-2">
            <span className="text-sm font-medium">{t("Bu hafta")}</span>
            <span className={cn("font-mono text-2xl font-semibold", (w.pct ?? 0) >= 90 ? "text-destructive" : (w.pct ?? 0) >= 70 ? "text-warning" : "")}>{w.pct != null ? `${fmtNum(w.pct, 1)}%` : "—"}</span>
          </div>
          <Meter pct={w.pct} />
          <div className="flex flex-wrap justify-between gap-x-3 text-xs text-muted-foreground">
            <span>{t("{a} yangi token · {b}", { a: M(w.new_tokens ?? 0), b: USD(w.used_usd ?? 0) })}</span>
            <span>{t("yangilanadi {t}", { t: when(w.resets_at) })}</span>
          </div>
          {w.other_pct ? <div className="flex flex-wrap gap-x-3 text-xs"><span>{t("Claude Code (qurilmalar)")}: <b className="font-mono">{fmtNum(w.code_pct ?? 0, 1)}%</b></span>
            <span>{t("Telefon, claude.ai chat, Cowork")}: <b className="font-mono">{fmtNum(w.other_pct, 1)}%</b></span></div> : null}
          {src && <div className="text-[11px] text-muted-foreground">{src}{w.pct_source === "calibrated" && w.since_real_usd != null ? ` · ${t("o'shandan beri +{b}", { b: USD(w.since_real_usd) })}` : ""}</div>}
          {w.pct_source === "calibrated" && (w.real_age_h ?? 0) >= 6 && <div className="flex items-center gap-2 rounded-lg bg-warning/10 px-3 py-2 text-xs text-warning">
            <ShieldAlert className="size-3.5 shrink-0" />{t("Haqiqiy foiz {t} olingan — ko'rsatkich taxminiy. Aniq qilish: Claude Code'da /usage buyrug'i yoki pastda claude.ai dagi foizni kiriting.", { t: ago(w.real_at) })}</div>}
        </div>
      ) : (
        <div className="rounded-lg bg-muted/60 p-3 text-xs text-muted-foreground">{t("Haftalik foiz hali noma'lum. U faqat shu akkauntning haqiqiy ma'lumotidan olinadi: Claude Code status satri (CLI) yoki claude.ai dagi foizni qo'lda kiritish.")}</div>
      )}
      {w.five_pct != null && (
        <div className="grid gap-1">
          <div className="flex justify-between text-xs"><span>{t("5 soat")}</span><span className="font-mono">{fmtNum(w.five_pct)}%</span></div>
          <Meter pct={w.five_pct} />
          <div className="text-[11px] text-muted-foreground">{t("yangilanadi {t}", { t: when(w.five_resets_at) })}</div>
        </div>
      )}
      {w.runs_out_at && (
        <div className={cn("flex items-center gap-2 rounded-lg px-3 py-2 text-xs", w.before_reset ? "bg-destructive/10 text-destructive" : "bg-success/10 text-success")}>
          <ShieldAlert className="size-3.5 shrink-0" />{w.before_reset ? t("Shu sur'atda {t} da tugaydi — yangilanishdan oldin", { t: when(w.runs_out_at) }) : t("Shu sur'atda yangilanishgacha yetadi")}
        </div>
      )}
      {a.mine_week && <div className="text-xs text-muted-foreground">{t("7 kun (sizning qurilmalaringizda): {a} yangi token · {b}", { a: M(a.mine_week.new_tokens), b: USD(a.mine_week.cost_usd) })}</div>}
      {a.tip && <div className="flex items-center gap-2 text-xs"><ShieldAlert className="size-3.5 text-warning" />{t(a.tip)}</div>}
      {admin && <ManualLimit a={a} onSave={(body) => onPatch(a.id, body)} />}
      {admin && a.manual && !a.last_used_at && <Button variant="ghost" size="sm" className="justify-self-start text-destructive" onClick={() => void onDelete(a)}><Trash2 />{t("Ro'yxatdan o'chirish")}</Button>}
    </Card>
  );
}

/* ------------------------------------------------------------------ egasini almashtirish taklifi */
function OwnerOffers({ devices, scope }: { devices: DeviceRow[]; scope: Scope }) {
  const t = useT();
  const qc = useQueryClient();
  const me = useAuth((s) => s.user?.id);
  const list = devices.filter((d) => d.pending_owner && d.status === "active");
  if (!list.length) return null;
  const act = async (d: DeviceRow, action: "accept" | "decline") => {
    try {
      if (scope === "admin") await api.patch(`${B}devices/${d.id}/`, { pending: action });
      else await api.post(`${B}me/devices/${d.id}/owner/`, { action });
      void qc.invalidateQueries({ queryKey: ["aiu"] });
      toast.success(t(action === "accept" ? "Egasi almashtirildi" : "Taklif rad etildi"));
    } catch (e) { toast.error(errorMessage(e)); }
  };
  return (
    <div className="mb-5 grid gap-2">
      {list.map((d) => {
        const forMe = d.pending_owner?.id === me;
        return (
          <div key={d.id} className="flex flex-wrap items-center gap-3 rounded-xl border border-warning/40 bg-warning/10 px-4 py-3 text-sm">
            <UserRoundCog className="size-5 shrink-0 text-warning" />
            <div className="min-w-0 flex-1">
              <div className="font-medium">{t("{h} kompyuteri allaqachon ro'yxatda", { h: d.hostname })}</div>
              <div className="text-xs text-muted-foreground">{t("Hozirgi egasi: {a}. Ulagan: {b}. Egasini almashtirasizmi? Sarf tarixi qurilma bilan birga o'tadi.", { a: d.owner?.full_name ?? "—", b: d.pending_owner?.full_name ?? "—" })}</div>
            </div>
            {(scope === "admin" || forMe) && <Button size="sm" onClick={() => void act(d, "accept")}><Check />{t(forMe ? "O'zimga o'tkazish" : "Almashtirish")}</Button>}
            <Button size="sm" variant="outline" onClick={() => void act(d, "decline")}>{t(scope === "me" && !forMe ? "Menda qolsin" : "Rad etish")}</Button>
          </div>
        );
      })}
    </div>
  );
}

/* ------------------------------------------------------------------ tarif rejasi (administrator) */
function Planning() {
  const { t, M } = useFmt();
  const q = useQuery({ queryKey: ["aiu", "planning"], queryFn: async () => (await api.get<{ limits: Record<string, number> | null; measured: string[]; people: PlanRow[] } & PlansData>(`${B}planning/`)).data, refetchInterval: LIVE });
  const [edit, setEdit] = useState(false);
  if (!q.data) return <Skeleton className="h-40" />;
  const lim = q.data.limits;
  const price = Object.fromEntries(q.data.plans.map((p) => [p.key, p]));
  return (
    <ChartCard title={t("Tarif rejasi — kimga qaysi tarif")} description={t("4 hafta, xodim bo'yicha. Tavsiya — eng yuqori haftaga 20% zaxira bilan yetadigan eng arzon tarif; limitlar haqiqiy foizdan hisoblanadi.")}
      actions={<Button variant="outline" size="sm" onClick={() => setEdit(true)}><Coins />{t("Tariflar va narxlar")}</Button>}>
      <div className="mb-3 overflow-x-auto"><table className="w-full min-w-[720px] text-xs">
        <thead><tr className="border-b text-left text-muted-foreground">{["Tarif", "Oyiga", "Yillik (oyiga)", `NDS ${fmtNum(q.data.vat_pct)}% bilan`, "Limit (Pro = 1)", "Haftalik limit ≈", ""].map((h) => <th key={h} className="px-2 py-1.5 font-medium">{t(h)}</th>)}</tr></thead>
        <tbody>{q.data.plans.filter((p) => p.price_net != null).map((p) => (
          <tr key={p.key} className="border-b last:border-0">
            <td className="px-2 py-1.5 font-medium">{p.name}{p.per_seat && <span className="ml-1 text-muted-foreground">/ {t("o'rin")}</span>}</td>
            <td className="px-2 py-1.5 font-mono">{p.monthly_usd != null ? PR(p.monthly_usd) : "—"}</td>
            <td className="px-2 py-1.5 font-mono">{p.annual_monthly_usd != null ? PR(p.annual_monthly_usd) : "—"}</td>
            <td className="px-2 py-1.5 font-mono font-semibold">{p.price_gross != null ? PR(p.price_gross) : "—"}</td>
            <td className="px-2 py-1.5 font-mono">{p.usage_x != null ? `${fmtNum(p.usage_x, 2)}×` : "—"}</td>
            <td className={cn("px-2 py-1.5 font-mono", q.data.measured.includes(p.key) && "text-success")}>{lim?.[p.key] != null ? `${USD(lim[p.key])}${q.data.measured.includes(p.key) ? " ✓" : ""}` : "—"}</td>
            <td className="px-2 py-1.5 text-muted-foreground">{p.note}</td>
          </tr>))}</tbody></table>
        <p className="mt-1 text-[11px] text-muted-foreground">{t("Narxlar — claude.com/pricing (soliqsiz), tekshirilgan: {d}. Haftalik limit — API narxi ekvivalentida; ✓ — haqiqiy foizdan o'lchangan.", { d: q.data.prices_checked_at ?? "—" })}</p></div>
      {!lim && <div className="mb-3 rounded-lg bg-muted/60 p-3 text-xs text-muted-foreground">{t("Tavsiya uchun kamida bitta akkauntning haqiqiy haftalik foizi va tarifi kerak (yuqorida «claude.ai dagi foizni kiritish»).")}</div>}
      <div className="overflow-x-auto"><table className="w-full min-w-[820px] text-sm">
        <thead><tr className="border-b text-left text-xs text-muted-foreground">{["Xodim", "Akkaunt / tarif", "4 hafta (yangi token)", "Shu hafta", "Eng yuqori hafta", "Tavsiya"].map((h) => <th key={h} className="px-3 py-2 font-medium">{t(h)}</th>)}</tr></thead>
        <tbody>{q.data.people.map((p, i) => {
          const mx = Math.max(1, ...p.weeks);
          return (
            <tr key={p.owner?.id ?? `n${i}`} className="border-b last:border-0">
              <td className="px-3 py-2.5">{p.owner ? <><div className="font-medium">{p.owner.full_name}</div><div className="text-xs text-muted-foreground">{p.owner.email}</div></> : <span className="text-muted-foreground">{t("Egasi biriktirilmagan")}</span>}</td>
              <td className="px-3 py-2.5 text-xs">{p.account ? <><div>{p.account.email}</div><div className="text-muted-foreground">{PLANS[p.account.plan] ?? "—"}{p.account.pct != null ? ` · ${fmtNum(p.account.pct, 1)}%` : ""}</div></> : "—"}</td>
              <td className="px-3 py-2.5"><div className="flex h-8 items-end gap-1">{[...p.weeks].reverse().map((w, j) => <div key={j} title={M(w)} className="w-4 rounded-sm bg-primary/70" style={{ height: `${Math.max(6, (w / mx) * 100)}%` }} />)}</div></td>
              <td className="px-3 py-2.5 font-mono text-xs">{M(p.this_week)}<div className="text-muted-foreground">{USD(p.usd_weeks[0])}</div></td>
              <td className="px-3 py-2.5 font-mono text-xs">{M(p.peak_week)}<div className="text-muted-foreground">{USD(p.peak_usd)}{p.peak_pct_of_plan != null ? ` · ${p.peak_pct_of_plan}%` : ""}</div></td>
              <td className="px-3 py-2.5">{p.suggest ? <><Badge className={cn(p.account?.plan && p.account.plan !== p.suggest && "bg-warning text-warning-foreground")}>{PLANS[p.suggest] ?? p.suggest}</Badge>
                {price[p.suggest]?.price_gross != null && <div className="mt-0.5 text-[11px] text-muted-foreground">{t("{p}/oy NDS bilan", { p: PR(price[p.suggest].price_gross!) })}</div>}</> : <span className="text-xs text-muted-foreground">—</span>}</td>
            </tr>);
        })}</tbody></table></div>
      <PlansDialog open={edit} onOpenChange={setEdit} data={q.data} />
    </ChartCard>
  );
}

interface PlanPriceRow { key: string; name: string; monthly_usd: number | null; annual_monthly_usd: number | null; usage_x: number | null; per_seat: boolean; note: string; price_net: number | null; price_gross: number | null }
interface PlansData { plans: PlanPriceRow[]; vat_pct: number; prices_checked_at: string | null }

/** Tariflar narxi va NDS — administrator claude.com/pricing ga qarab yangilaydi. */
function PlansDialog({ open, onOpenChange, data }: { open: boolean; onOpenChange: (v: boolean) => void; data: PlansData }) {
  const t = useT();
  const qc = useQueryClient();
  const [vat, setVat] = useState(String(data.vat_pct));
  const [rows, setRows] = useState<Record<string, Partial<PlanPriceRow>>>({});
  const [busy, setBusy] = useState(false);
  const val = (p: PlanPriceRow, f: "monthly_usd" | "annual_monthly_usd" | "usage_x") => String(rows[p.key]?.[f] ?? p[f] ?? "");
  const set = (k: string, f: string, v: string) => setRows((r) => ({ ...r, [k]: { ...r[k], [f]: v } }));
  const save = async () => {
    setBusy(true);
    try {
      await api.patch(`${B}plans/`, { vat_pct: vat, plans: Object.entries(rows).map(([key, v]) => ({ key, ...v })) });
      toast.success(t("Saqlandi")); setRows({});
      void qc.invalidateQueries({ queryKey: ["aiu"] });
      onOpenChange(false);
    } catch (e) { toast.error(errorMessage(e)); } finally { setBusy(false); }
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader><DialogTitle>{t("Tariflar va narxlar")}</DialogTitle>
          <DialogDescription>{t("Narxlar soliqsiz, USD (claude.com/pricing). NDS barcha obuna hisob-kitoblariga qo'shiladi. Limit nisbati — haftalik limit Pro ga nisbatan.")}</DialogDescription></DialogHeader>
        <div className="flex items-center gap-2 text-sm"><span>{t("NDS, %")}</span><Input value={vat} onChange={(e) => setVat(e.target.value)} className="h-8 w-20" /></div>
        <div className="max-h-[50vh] overflow-y-auto"><table className="w-full text-sm">
          <thead><tr className="text-left text-xs text-muted-foreground">{["Tarif", "Oyiga, $", "Yillik (oyiga), $", "Limit (Pro = 1)"].map((h) => <th key={h} className="px-1 py-1 font-medium">{t(h)}</th>)}</tr></thead>
          <tbody>{data.plans.map((p) => (
            <tr key={p.key}><td className="px-1 py-1 font-medium">{p.name}</td>
              {(["monthly_usd", "annual_monthly_usd", "usage_x"] as const).map((f) => <td key={f} className="px-1 py-1"><Input value={val(p, f)} onChange={(e) => set(p.key, f, e.target.value)} className="h-8 w-24 text-xs" /></td>)}
            </tr>))}</tbody></table></div>
        <DialogFooter><Button onClick={() => void save()} disabled={busy}>{t("Saqlash")}</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/* ------------------------------------------------------------------ qurilmalar jadvali */
function Spark({ v }: { v: number[] }) {
  const mx = Math.max(1, ...v);
  return <div className="flex h-7 w-28 items-end gap-[2px]">{v.map((x, i) => <div key={i} className={cn("flex-1 rounded-[2px]", x ? "bg-primary/70" : "bg-muted")} style={{ height: `${x ? Math.max(10, (x / mx) * 100) : 8}%` }} />)}</div>;
}

type DevFilter = "all" | "on" | "off" | "revoked";

const WHY: Record<string, string> = { account: "shu Claude akkaunti", os_user: "shu Windows / Mac foydalanuvchisi", hostname: "shu kompyuter nomi" };

/** Administrator: qurilma egasini biriktirish / almashtirish (taklif — shu akkaunt yoki foydalanuvchi nomidagi boshqa qurilma egasi). */
function OwnerCell({ d, onProfile }: { d: DeviceRow; onProfile: (o: UserRef) => void }) {
  const t = useT();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const dq = useDeferredValue(q);
  const users = useQuery({ queryKey: ["aiu", "users", dq], queryFn: async () => (await api.get<UserRef[]>(`${B}users/?q=${encodeURIComponent(dq)}`)).data, enabled: open });
  const set = async (owner: number | null) => {
    try {
      await api.patch(`${B}devices/${d.id}/`, { owner });
      toast.success(owner ? t("Ega biriktirildi") : t("Ega olib tashlandi"));
      setOpen(false);
      void qc.invalidateQueries({ queryKey: ["aiu"] });
    } catch (e) { toast.error(errorMessage(e)); }
  };
  const s = d.owner_suggest;
  return (
    <div className="min-w-0">
      {d.owner ? (
        <button type="button" className="text-left hover:underline" onClick={() => onProfile(d.owner!)}>
          <div className="text-sm">{d.owner.full_name}</div>
          <div className="text-xs text-muted-foreground">{[d.owner.email, d.owner.telegram && `@${d.owner.telegram}`].filter(Boolean).join(" · ")}</div>
        </button>
      ) : (
        <div className="grid gap-1">
          <span className="text-xs text-warning">{t("Egasi biriktirilmagan")}</span>
          {s && <Button size="sm" variant="outline" className="h-auto justify-start whitespace-normal py-1 text-left text-xs" title={t("{why}: {via}", { why: t(WHY[s.why]), via: s.via })}
            onClick={() => void set(s.id)}><UserRoundCog className="size-3.5" />{t("Biriktirish: {n}", { n: s.full_name })}</Button>}
        </div>
      )}
      {d.status !== "revoked" && (
        <Popover open={open} onOpenChange={(v) => { setOpen(v); if (!v) setQ(""); }}>
          <PopoverTrigger asChild><button type="button" className="mt-0.5 text-[11px] text-primary hover:underline">{d.owner ? t("almashtirish") : t("tanlash")}</button></PopoverTrigger>
          <PopoverContent align="start" className="w-80">
            {s && !d.owner && <p className="text-[11px] text-muted-foreground">{t("Taklif: {n} — {why} ({via})", { n: s.full_name, why: t(WHY[s.why]), via: s.via })}</p>}
            <Input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("Ism, email yoki Telegram")} className="h-8 text-xs" />
            <div className="max-h-64 overflow-y-auto">
              {(users.data ?? []).map((u) => (
                <button key={u.id} type="button" onClick={() => void set(u.id)} className={cn("flex w-full flex-col rounded-md px-2 py-1.5 text-left hover:bg-muted", d.owner?.id === u.id && "bg-muted")}>
                  <span className="text-sm">{u.full_name}</span><span className="text-[11px] text-muted-foreground">{[u.email, u.telegram && `@${u.telegram}`].filter(Boolean).join(" · ")}</span>
                </button>))}
              {users.data && !users.data.length && <p className="p-2 text-xs text-muted-foreground">{t("Topilmadi")}</p>}
            </div>
            {d.owner && <Button size="sm" variant="ghost" className="text-destructive" onClick={() => void set(null)}><X />{t("Egasini olib tashlash")}</Button>}
          </PopoverContent>
        </Popover>
      )}
    </div>
  );
}

function DevicesTable({ devices, admin, onAnalyze, onRevoke, onDetails, onOwner }: { devices: DeviceRow[]; admin: boolean; onAnalyze: (id: number) => void; onRevoke: (d: DeviceRow) => void; onDetails: (d: DeviceRow) => void; onOwner: (o: UserRef) => void }) {
  const { t, M, ago } = useFmt();
  const [q, setQ] = useState("");
  const [f, setF] = useState<DevFilter>("all");
  const rows = useMemo(() => devices
    .filter((d) => (f === "revoked" ? d.status === "revoked" : d.status !== "revoked"))
    .filter((d) => f === "on" ? online(d.last_seen_at) === "on" : f === "off" ? online(d.last_seen_at) !== "on" : true)
    .filter((d) => !q || [d.hostname, d.os_user, d.model, d.owner?.full_name, d.owner?.email, d.account?.email].join(" ").toLowerCase().includes(q.toLowerCase()))
    .sort((a, b) => (b.usage?.d7?.new_tokens ?? 0) - (a.usage?.d7?.new_tokens ?? 0)), [devices, f, q]);
  const counts = { on: devices.filter((d) => d.status !== "revoked" && online(d.last_seen_at) === "on").length, revoked: devices.filter((d) => d.status === "revoked").length };
  return (
    <Card className="gap-0 overflow-hidden p-0">
      <div className="flex flex-wrap items-center gap-2 border-b p-4">
        <div className="mr-auto">
          <h3 className="flex items-center gap-2 text-sm font-semibold"><Laptop className="size-4" />{t("Qurilmalar")}</h3>
          <p className="text-xs text-muted-foreground">{t("{n} ta · {o} ta onlayn · bitta kompyuter — bitta yozuv", { n: devices.length - counts.revoked, o: counts.on })}</p>
        </div>
        <div className="relative"><Search className="absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-muted-foreground" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("Qidirish")} className="h-8 w-48 pl-8 text-xs" /></div>
        <Seg value={f} onChange={setF} t={t} items={[["all", "Faol"], ["on", "Onlayn"], ["off", "Oflayn"], ...(counts.revoked ? [["revoked", "Bekor qilingan"] as [DevFilter, string]] : [])]} />
      </div>
      <div className="overflow-x-auto"><table className="w-full min-w-[1080px] text-sm">
        <thead><tr className="border-b bg-muted/40 text-left text-[11px] uppercase tracking-wide text-muted-foreground">
          {["Qurilma", ...(admin ? ["Xodim"] : []), "Claude akkaunti", "24 soat", "7 kun", "30 kun", "14 kun", "Signal", ""].map((h, i) => <th key={i} className="px-4 py-2.5 font-medium">{h && t(h)}</th>)}
        </tr></thead>
        <tbody>{rows.map((d) => {
          const st = online(d.last_seen_at);
          const u = d.usage;
          return (
            <tr key={d.id} className={cn("group border-b last:border-0 hover:bg-muted/30", d.status === "revoked" && "opacity-60")}>
              <td className="px-4 py-3">
                <div className="flex items-center gap-2.5">
                  <div className="relative grid size-9 shrink-0 place-items-center rounded-lg bg-muted">
                    {d.platform === "mac" ? <Apple className="size-4" /> : <MonitorSmartphone className="size-4" />}
                    <span className={cn("absolute -right-0.5 -top-0.5 size-2.5 rounded-full ring-2 ring-card", st === "on" ? "bg-success" : st === "idle" ? "bg-warning" : "bg-destructive")} />
                  </div>
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5"><span className="font-medium">{d.hostname}</span><span className="text-xs text-muted-foreground">/ {d.os_user}</span>
                      {d.pending_owner && <Badge variant="outline" className="border-warning/50 text-[10px] text-warning">{t("egasi almashmoqda")}</Badge>}
                      {d.status !== "revoked" && d.agent_version && d.agent_version < "1.2.0" && <Badge variant="outline" className="border-warning/50 text-[10px] text-warning" title={t("Eski agent o'zini yangilay olmaydi: shu kompyuterda «Qurilmani ulash» buyrug'ini bir marta qayta ishga tushiring (yozuv o'sha qoladi).")}>{t("agentni yangilang")}</Badge>}</div>
                    <div className="max-w-72 truncate text-xs text-muted-foreground">{[d.os.replace("Microsoft ", ""), d.model, d.agent_version && `v${d.agent_version}`, d.otel ? t("telemetriya") : t("faqat log")].filter(Boolean).join(" · ")}</div>
                    {d.status !== "revoked" && (() => { const x = diagIssue(d.diag); return x && <div className="max-w-72 truncate text-xs text-warning" title={t(x.key, x.vars)}>{t(x.key, x.vars)}</div>; })()}
                  </div>
                </div>
              </td>
              {admin && <td className="max-w-64 px-4 py-3"><OwnerCell d={d} onProfile={onOwner} /></td>}
              <td className="px-4 py-3">{d.account ? <><div className="max-w-56 truncate text-xs">{d.account.email}</div><div className="text-[11px] text-muted-foreground">{ago(d.account_seen_at)}</div></> : <span className="text-muted-foreground">—</span>}
                {d.diag?.desktop_account && d.diag.desktop_account !== d.account?.email && <div className="max-w-56 truncate text-[11px] text-muted-foreground" title={t("Claude desktop ilovasida kirilgan akkaunt")}>{t("Desktop")}: {d.diag.desktop_account}</div>}</td>
              {(["d1", "d7", "d30"] as const).map((k) => (
                <td key={k} className="px-4 py-3 font-mono text-xs">{u?.[k] ? <><div>{M(u[k]!.new_tokens)}</div><div className="text-muted-foreground">{USD(u[k]!.cost_usd)}</div></> : <span className="text-muted-foreground">—</span>}</td>
              ))}
              <td className="px-4 py-3"><Spark v={d.spark} /></td>
              <td className="px-4 py-3 text-xs"><div>{ago(d.last_seen_at)}</div><div className="text-[11px] text-muted-foreground">{t("ishlatilgan {t}", { t: ago(d.last_use) })}</div></td>
              <td className="px-4 py-3 text-right">
                <div className="flex justify-end gap-1">
                  {d.status !== "revoked" && (admin || d.owner) && !(d.pending_owner && !d.usage) && <Button variant="ghost" size="sm" onClick={() => onDetails(d)}><Blocks />{t("Batafsil")}</Button>}
                  {d.status !== "revoked" && u && <Button variant="ghost" size="sm" onClick={() => onAnalyze(d.id)}><BarChart3 />{t("Analitika")}</Button>}
                  {d.status !== "revoked" && (admin || d.owner) && !(d.pending_owner && !d.usage) && <Button variant="ghost" size="icon" className="text-destructive" aria-label={t("Bekor qilish")} onClick={() => onRevoke(d)}><Trash2 /></Button>}
                </div>
              </td>
            </tr>);
        })}</tbody></table></div>
      {rows.length === 0 && <div className="p-10 text-center text-sm text-muted-foreground">{devices.length ? t("Mos qurilma yo'q") : t("Hali qurilma ulanmagan")}</div>}
    </Card>
  );
}

/* ------------------------------------------------------------------ erkin analitika */
function bucketLabel(b: string, step: Step, sameDay: boolean) {
  if (step === "hour") return sameDay ? b.slice(11, 16) : `${b.slice(8, 10)}.${b.slice(5, 7)} ${b.slice(11, 13)}h`;
  if (step === "month") return `${b.slice(5, 7)}.${b.slice(0, 4)}`;
  return `${b.slice(8, 10)}.${b.slice(5, 7)}`;
}

function rangeOf(preset: string, from: string, to: string, week: { start?: string; resets_at?: string } | undefined): [string, string] {
  const now = new Date();
  const back = (h: number) => new Date(now.getTime() - h * 3600_000);
  if (preset === "24h") return [back(24).toISOString(), now.toISOString()];
  if (preset === "7d") return [back(24 * 7).toISOString(), now.toISOString()];
  if (preset === "90d") return [back(24 * 90).toISOString(), now.toISOString()];
  if (preset === "week" && week?.start) return [week.start, now.toISOString()];
  if (preset === "week") { const d = nextMonday3(); d.setDate(d.getDate() - 7); return [d.toISOString(), now.toISOString()]; }
  if (preset === "month") return [new Date(now.getFullYear(), now.getMonth(), 1).toISOString(), now.toISOString()];
  if (preset === "custom" && from && to) return [from, to];
  return [back(24 * 30).toISOString(), now.toISOString()];
}

function Delta({ cur, prev }: { cur: number; prev: number }) {
  const t = useT();
  if (!prev) return <span>{t("oldingi davrda yo'q")}</span>;
  const d = ((cur - prev) / prev) * 100;
  const up = d >= 0;
  return <span className={cn("inline-flex items-center gap-0.5", up ? "text-warning" : "text-success")}>{up ? <ArrowUpRight className="size-3" /> : <ArrowDownRight className="size-3" />}{fmtNum(Math.abs(d))}% {t("oldingi davrga nisbatan")}</span>;
}

export function AiUsageApp({ scope = "admin" }: { scope?: Scope }) {
  const { t, M, val } = useFmt();
  const qc = useQueryClient();
  const P = base(scope);
  const admin = scope === "admin";
  const [preset, setPreset] = useState("30d");
  const [from, setFrom] = useState(() => isoDay(new Date(Date.now() - 30 * 864e5)));
  const [to, setTo] = useState(() => isoDay(new Date()));
  const [step, setStep] = useState<Step | "auto">("auto");
  const [group, setGroup] = useState<Group>("model");
  const [metric, setMetric] = useState<Metric>("new_tokens");
  const [kind, setKind] = useState<"bar" | "area">("bar");
  const [dev, setDev] = useState("");
  const [acc, setAcc] = useState("");
  const [enroll, setEnroll] = useState(false);
  const [prof, setProf] = useState<ProfileTarget | null>(null);
  const [addAcc, setAddAcc] = useState(false);
  const chartRef = useRef<HTMLDivElement>(null);
  const get = async <R,>(u: string) => (await api.get<R>(P + u)).data;

  const devices = useQuery({ queryKey: ["aiu", scope, "devices"], queryFn: () => get<DeviceRow[]>("devices/"), refetchInterval: LIVE });
  const accounts = useQuery({ queryKey: ["aiu", scope, "limits"], queryFn: () => get<AccountRow[]>(admin ? "limits/" : "accounts/"), refetchInterval: LIVE });
  const week0 = accounts.data?.find((a) => a.limits.known)?.limits;
  const [f0, t0] = rangeOf(preset, preset === "custom" ? new Date(`${from}T00:00`).toISOString() : "", preset === "custom" ? new Date(`${to}T23:59`).toISOString() : "", week0);
  // kalit daqiqagacha yaxlitlanadi — har render yangi so'rov bo'lmasin
  const fKey = f0.slice(0, 15);
  const qs = `from=${encodeURIComponent(f0)}&to=${encodeURIComponent(t0)}&group=${group}&metric=${metric}${step !== "auto" ? `&step=${step}` : ""}${dev ? `&device=${dev}` : ""}${acc ? `&account=${acc}` : ""}`;
  const an = useQuery({ queryKey: ["aiu", scope, "an", fKey, preset, from, to, step, group, metric, dev, acc], queryFn: () => get<Analytics>(`analytics/?${qs}`), refetchInterval: LIVE, placeholderData: (p) => p });
  const proj = useQuery({ queryKey: ["aiu", scope, "an-p", fKey, preset, from, to, dev], queryFn: () => get<Analytics>(`analytics/?from=${encodeURIComponent(f0)}&to=${encodeURIComponent(t0)}&group=project&step=month${dev ? `&device=${dev}` : ""}`), refetchInterval: LIVE, placeholderData: (p) => p });
  const tool = useQuery({ queryKey: ["aiu", scope, "an-t", fKey, preset, from, to, dev], queryFn: () => get<Analytics>(`analytics/?from=${encodeURIComponent(f0)}&to=${encodeURIComponent(t0)}&group=tool&step=month${dev ? `&device=${dev}` : ""}`), refetchInterval: LIVE, placeholderData: (p) => p });

  const A = an.data;
  const chart = useMemo(() => {
    if (!A) return { rows: [] as Record<string, number | string>[], keys: [] as { id: string; name: string }[] };
    const sameDay = A.buckets.length > 0 && A.buckets[0].slice(0, 10) === A.buckets[A.buckets.length - 1].slice(0, 10);
    const keys = Object.keys(A.data).sort((a, b) => (a === "__other" ? 1 : b === "__other" ? -1 : A.data[b].reduce((s, x) => s + x, 0) - A.data[a].reduce((s, x) => s + x, 0)))
      .map((k) => { const s = A.series.find((x) => String(x.key) === k); return { id: k, name: seriesLabel(A.group, k === "None" ? null : k === "__other" ? "__other" : (s?.key ?? k), s?.label ?? null, t) }; });
    const rows = A.buckets.map((b, i) => {
      const r: Record<string, number | string> = { b: bucketLabel(b, A.step, sameDay) };
      for (const k of keys) r[k.id] = A.data[k.id][i];
      return r;
    });
    return { rows, keys };
  }, [A, t]);
  const stats = useMemo(() => {
    if (!A) return null;
    const sums = A.buckets.map((_, i) => Object.values(A.data).reduce((s, v) => s + v[i], 0));
    const nz = sums.filter((x) => x > 0);
    const peakI = sums.indexOf(Math.max(...sums));
    return { avg: nz.length ? nz.reduce((s, x) => s + x, 0) / sums.length : 0, peak: sums[peakI] ?? 0, peakAt: A.buckets[peakI], active: nz.length, n: sums.length };
  }, [A]);
  const heatMetric = metric === "requests" ? "requests" : metric === "cost_usd" ? "cost_usd" : "new_tokens";
  const heat = A?.heat[heatMetric];
  const heatMax = heat ? Math.max(1, ...heat.flat()) : 1;
  const subs = (accounts.data ?? []).reduce((a, x) => a + Number(x.monthly_cost_usd || 0), 0);
  const days = A ? Math.max(1, (new Date(A.to).getTime() - new Date(A.from).getTime()) / 864e5) : 30;
  const stepName = t(STEPS.find((s) => s[0] === A?.step)?.[1] ?? "Kun").toLowerCase();
  const fmt = (v: number) => val(metric, v);

  const patchAccount = async (id: number, body: object) => {
    try { await api.patch(`${B}accounts/${id}/`, body); void qc.invalidateQueries({ queryKey: ["aiu"] }); toast.success(t("Saqlandi")); } catch (e) { toast.error(errorMessage(e)); throw e; }
  };
  const revoke = async (d: DeviceRow) => {
    if (!confirm(t("{d}: qurilma tokeni bekor qilinsinmi? Sarf tarixi saqlanadi.", { d: `${d.hostname} / ${d.os_user}` }))) return;
    try { await api.delete(`${P}devices/${d.id}/`); void qc.invalidateQueries({ queryKey: ["aiu"] }); toast.success(t("Bekor qilindi")); } catch (e) { toast.error(errorMessage(e)); }
  };
  const analyze = (id: number) => { setDev(String(id)); setGroup("model"); chartRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }); };
  const devList = (devices.data ?? []).filter((d) => d.status !== "revoked" && (admin || d.usage));
  const accList = accounts.data ?? [];
  const noData = A && A.total.requests === 0 && A.total.new_tokens === 0;

  const top = (x: Analytics | undefined, g: Group, title: string, hint: string, Icon: typeof FolderKanban, legend?: ReactNode) => {
    const items = (x?.series ?? []).slice(0, 10);
    const mx = Math.max(1, ...items.map((i) => i[metric]));
    const total = (x?.series ?? []).reduce((s, i) => s + i[metric], 0) || 1;
    return (
      <ChartCard title={title} description={hint}>
        {!x ? <Skeleton className="h-64" /> : !items.length ? <EmptyState icon={Icon} title={t("Hali ma'lumot yo'q")} hint={t("Loyiha ma'lumoti agent 1.2.0 dan keladi")} /> : (
          <div className="grid gap-2.5">{items.map((i, n) => (
            <div key={String(i.key)} className="grid gap-1" title={g === "tool" ? toolHint(i.key, t) : undefined}>
              <div className="flex items-baseline gap-2 text-sm"><span className="min-w-0 flex-1 truncate">{seriesLabel(g, i.key, i.label, t)}
                {i.owners?.length ? <span className="ml-1.5 text-[11px] text-muted-foreground">· {i.owners.join(", ")}</span> : null}</span>
                <span className="font-mono text-xs">{fmt(i[metric])}</span><span className="w-10 text-right text-[11px] text-muted-foreground">{fmtNum((i[metric] / total) * 100)}%</span></div>
              <div className="h-1.5 overflow-hidden rounded-full bg-muted"><div className="h-full rounded-full" style={{ width: `${(i[metric] / mx) * 100}%`, background: SERIES[n % SERIES.length] }} /></div>
            </div>))}
          </div>)}
        {legend}
      </ChartCard>
    );
  };

  return (
    <Page>
      <PageHeader title={t(admin ? "AI sarfi" : "Mening AI sarfim")}
        description={t(admin ? "Claude akkauntlari va qurilmalarning token sarfi. Faqat Claude Code sarfi qurilma bo'yicha ko'rinadi; claude.ai chat va telefon — akkauntning umumiy limitida." : "Sizning qurilmalaringizdagi Claude Code sarfi va qaysi Claude akkaunti ishlatilayotgani. Faqat sonlar yuboriladi — suhbat matni va fayllar emas.")}
        actions={<>
          <span className="hidden items-center gap-1.5 text-xs text-muted-foreground sm:flex"><span className="relative flex size-2"><span className="absolute inline-flex size-full animate-ping rounded-full bg-success opacity-60" /><span className="relative inline-flex size-2 rounded-full bg-success" /></span>{t("jonli · 30 s")}</span>
          <Button variant="outline" size="icon" onClick={() => void qc.invalidateQueries({ queryKey: ["aiu"] })} aria-label={t("Yangilash")}><RefreshCw className={cn(an.isFetching && "animate-spin")} /></Button>
          {!admin && <Button variant="outline" onClick={() => setProf({ me: true, title: t("Mening Claude muhitim") })}><Blocks />{t("Claude muhitim")}</Button>}
          {admin && <Button variant="outline" asChild><Link href="/ai/report"><FileBarChart />{t("Rahbariyat hisoboti")}</Link></Button>}
          <Button onClick={() => setEnroll(true)}><Plus />{t("Qurilmani ulash")}</Button>
        </>} />

      <OwnerOffers devices={devices.data ?? []} scope={scope} />

      {(accList.length > 0 || admin) && (
        <section className="mb-6">
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <h2 className="mr-auto flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-muted-foreground"><Users className="size-3.5" />{t(admin ? "Akkauntlar va haftalik limit" : "Ishlatilgan Claude akkauntlari")}</h2>
            {admin && <Popover><PopoverTrigger asChild><Button variant="ghost" size="sm"><Smartphone />{t("Telefon va boshqa qurilmalar")}</Button></PopoverTrigger>
              <PopoverContent align="end" className="w-96 text-xs leading-relaxed">
                <p>{t("Telefon, claude.ai sayti va Cowork sarfi qurilmalar jadvalida ko'rinmaydi (u yerda agent yo'q), lekin akkauntning haqiqiy haftalik foiziga kiradi. Claude Code taqsimoti kelganda kartada alohida ko'rsatiladi: «Claude Code» va «Telefon, claude.ai chat, Cowork».")}</p>
                <p>{t("Akkauntga ulangan qurilmalarni (Local devices) o'chirish va sessiyalardan chiqish — faqat claude.ai sozlamalarida: Anthropic buning uchun ochiq API bermaydi, akkaunt paroli yoki tokenini bu saytga berish xavfli. Team akkauntida a'zoni chiqarish — tashkilot administratori sozlamalarida.")}</p>
                <a href="https://claude.ai/settings" target="_blank" rel="noreferrer" className="font-medium text-primary hover:underline">claude.ai/settings →</a>
              </PopoverContent></Popover>}
            {admin && <Button size="sm" variant="outline" onClick={() => setAddAcc(true)}><Plus />{t("Akkaunt qo'shish")}</Button>}
          </div>
          <div className="grid gap-3 lg:grid-cols-2 2xl:grid-cols-3">{accList.map((a) => <AccountCard key={a.id} a={a} admin={admin} onPatch={patchAccount} all={accList} />)}</div>
        </section>
      )}

      {admin && <AccountHistory />}

      {/* filtrlar */}
      <div ref={chartRef} className="z-10 xl:sticky xl:top-0 -mx-1 mb-4 scroll-mt-4 rounded-xl border bg-background/85 p-3 shadow-sm backdrop-blur">
        <div className="flex flex-wrap items-center gap-2">
          <CalendarRange className="size-4 text-muted-foreground" />
          <Seg value={preset} onChange={setPreset} items={PRESETS} t={t} />
          {preset === "custom" && <div className="flex items-center gap-1">
            <Input type="date" value={from} max={to} onChange={(e) => setFrom(e.target.value)} className="h-8 w-36 text-xs" aria-label={t("dan")} />
            <span className="text-xs text-muted-foreground">—</span>
            <Input type="date" value={to} min={from} onChange={(e) => setTo(e.target.value)} className="h-8 w-36 text-xs" aria-label={t("gacha")} />
          </div>}
          <div className="ml-auto flex flex-wrap items-center gap-2">
            <Seg value={step} onChange={setStep} items={[["auto", "Avto"], ...STEPS]} t={t} />
          </div>
        </div>
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <Sel label={t("Guruhlash")} value={group} onChange={(v) => setGroup(v as Group)}>{GROUPS.filter((g) => admin || !g[2]).map(([k, l]) => <option key={k} value={k}>{t("Guruh: {g}", { g: t(l) })}</option>)}</Sel>
          <Sel label={t("Ko'rsatkich")} value={metric} onChange={(v) => setMetric(v as Metric)}>{METRICS.map(([k, l]) => <option key={k} value={k}>{t(l)}</option>)}</Sel>
          <Sel label={t("Qurilma")} value={dev} onChange={setDev}><option value="">{t("Barcha qurilmalar")}</option>{devList.map((d) => <option key={d.id} value={d.id}>{d.hostname}{admin && d.owner ? ` · ${d.owner.full_name}` : ""}</option>)}</Sel>
          {accList.length > 1 && <Sel label={t("Akkaunt")} value={acc} onChange={setAcc}><option value="">{t("Barcha akkauntlar")}</option>{accList.map((a) => <option key={a.id} value={a.id}>{a.email}</option>)}</Sel>}
          {(dev || acc) && <Button variant="ghost" size="sm" className="h-8 text-xs" onClick={() => { setDev(""); setAcc(""); }}><X className="size-3.5" />{t("Filtrni tozalash")}</Button>}
          <div className="ml-auto"><Seg value={kind} onChange={setKind} items={[["bar", "Ustun"], ["area", "Maydon"]]} t={t} /></div>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard icon={Zap} label={t("Yangi token")} value={A ? M(A.total.new_tokens) : "…"} hint={A ? <Delta cur={A.total.new_tokens} prev={A.prev.new_tokens} /> : t("input + output + kesh yozish")} tone="success" />
        <StatCard icon={Cpu} label={t("Kesh o'qish")} value={A ? M(A.total.cache_read) : "…"} hint={A ? t("Barcha token: {n}", { n: M(A.total.all_tokens) }) : ""} />
        <StatCard icon={Activity} label={t("So'rovlar")} value={A ? fmtNum(A.total.requests) : "…"} hint={A ? <Delta cur={A.total.requests} prev={A.prev.requests} /> : ""} />
        <StatCard icon={Coins} label={t("API narxidagi qiymat")} value={A ? USD(A.total.cost_usd) : "…"} hint={A ? (admin && subs ? t("Obuna: {s}/oy · 1 $ obunaga ≈ {r} $", { s: USD(subs), r: fmtNum(A.total.cost_usd / Math.max(1, (subs * days) / 30), 1) }) : <Delta cur={A.total.cost_usd} prev={A.prev.cost_usd} />) : ""} />
      </div>

      <ChartCard className="mt-4" title={t("{m} — {g} bo'yicha", { m: t(METRICS.find((x) => x[0] === metric)?.[1] ?? ""), g: t(GROUPS.find((g) => g[0] === group)?.[1] ?? "").toLowerCase() })}
        description={stats && A ? t("Har {s}: o'rtacha {a} · eng yuqori {p} ({w}) · faol {n}/{all}", { s: stepName, a: fmt(stats.avg), p: fmt(stats.peak), w: stats.peakAt ? bucketLabel(stats.peakAt, A.step, false) : "—", n: stats.active, all: stats.n }) : undefined}
        actions={kind === "bar" ? <BarChart3 className="size-4 text-muted-foreground" /> : <LineIcon className="size-4 text-muted-foreground" />}>
        {an.isError ? <ErrorState title={t("Yuklanmadi")} hint={errorMessage(an.error)} /> : !A ? <Skeleton className="h-80" /> : noData ? <EmptyState icon={Sparkles} title={t("Bu davrda ma'lumot yo'q")} hint={t(admin ? "Davrni kengaytiring yoki «Qurilmani ulash» bilan kompyuter ulang." : "Davrni kengaytiring yoki «Qurilmani ulash» tugmasini bosing.")} /> : (
          <div className={cn("h-80 transition-opacity", an.isFetching && an.isPlaceholderData && "opacity-60")}><ResponsiveContainer width="100%" height="100%">
            {kind === "bar" ? (
              <BarChart data={chart.rows} margin={{ left: -4, right: 4, top: 4 }}>
                <CartesianGrid vertical={false} stroke={CHART.grid} /><XAxis dataKey="b" {...axisProps} minTickGap={18} /><YAxis {...axisProps} tickFormatter={(v) => fmt(Number(v))} width={68} />
                <Tooltip {...tooltipStyle} formatter={(v) => fmt(Number(v))} /><Legend wrapperStyle={{ fontSize: 12 }} />
                {chart.keys.map((k, i) => <Bar key={k.id} dataKey={k.id} name={k.name} stackId="a" fill={SERIES[i % SERIES.length]} radius={i === chart.keys.length - 1 ? [4, 4, 0, 0] : 0} isAnimationActive={false} />)}
              </BarChart>
            ) : (
              <AreaChart data={chart.rows} margin={{ left: -4, right: 4, top: 4 }}>
                <CartesianGrid vertical={false} stroke={CHART.grid} /><XAxis dataKey="b" {...axisProps} minTickGap={18} /><YAxis {...axisProps} tickFormatter={(v) => fmt(Number(v))} width={68} />
                <Tooltip {...tooltipStyle} formatter={(v) => fmt(Number(v))} /><Legend wrapperStyle={{ fontSize: 12 }} />
                {chart.keys.map((k, i) => <Area key={k.id} dataKey={k.id} name={k.name} stackId="a" type="monotone" stroke={SERIES[i % SERIES.length]} fill={SERIES[i % SERIES.length]} fillOpacity={0.25} isAnimationActive={false} />)}
              </AreaChart>
            )}
          </ResponsiveContainer></div>)}
      </ChartCard>

      <div className="mt-4 grid gap-4 xl:grid-cols-5">
        <ChartCard className="xl:col-span-3" title={t("Taqsimot — {g} bo'yicha", { g: t(GROUPS.find((g) => g[0] === group)?.[1] ?? "").toLowerCase() })} description={t("Tanlangan davr, ko'rsatkich bo'yicha tartiblangan")}>
          {!A ? <Skeleton className="h-56" /> : (
            <div className="overflow-x-auto"><table className="w-full min-w-[560px] text-sm">
              <thead><tr className="border-b text-left text-[11px] uppercase tracking-wide text-muted-foreground">{["", "Yangi token", "Kesh o'qish", "So'rovlar", "API narxi ($)", "Ulush"].map((h, i) => <th key={i} className={cn("px-2 py-2 font-medium", i > 0 && "text-right")}>{h && t(h)}</th>)}</tr></thead>
              <tbody>{A.series.slice(0, 15).map((s, i) => {
                const share = (s[metric] / (A.series.reduce((x, y) => x + y[metric], 0) || 1)) * 100;
                return (
                  <tr key={String(s.key)} className="border-b last:border-0">
                    <td className="max-w-64 px-2 py-2"><div className="flex items-center gap-2"><span className="size-2.5 shrink-0 rounded-sm" style={{ background: SERIES[i % SERIES.length] }} /><span className="truncate">{seriesLabel(A.group, s.key, s.label, t)}</span></div></td>
                    <td className="px-2 py-2 text-right font-mono text-xs">{M(s.new_tokens)}</td>
                    <td className="px-2 py-2 text-right font-mono text-xs">{M(s.cache_read)}</td>
                    <td className="px-2 py-2 text-right font-mono text-xs">{fmtNum(s.requests)}</td>
                    <td className="px-2 py-2 text-right font-mono text-xs">{USD(s.cost_usd)}</td>
                    <td className="w-32 px-2 py-2"><div className="flex items-center gap-2"><div className="h-1.5 flex-1 overflow-hidden rounded-full bg-muted"><div className="h-full rounded-full bg-primary" style={{ width: `${share}%` }} /></div><span className="w-9 text-right text-[11px] text-muted-foreground">{fmtNum(share)}%</span></div></td>
                  </tr>);
              })}</tbody></table>
              {!A.series.length && <div className="p-6 text-center text-sm text-muted-foreground">{t("Bu davrda ma'lumot yo'q")}</div>}</div>)}
        </ChartCard>
        <ChartCard className="xl:col-span-2" title={t("Qachon ishlatiladi — hafta kuni × soat")} description={t("Rang to'qligi — {m}", { m: t(METRICS.find((x) => x[0] === heatMetric)?.[1] ?? "").toLowerCase() })}>
          {!heat ? <Skeleton className="h-56" /> : (
            <div className="overflow-x-auto"><div className="grid min-w-[360px] gap-[3px]" style={{ gridTemplateColumns: "26px repeat(24, minmax(0,1fr))" }}>
              <span />{Array.from({ length: 24 }, (_, h) => <span key={h} className="text-center text-[10px] text-muted-foreground">{h % 3 === 0 ? h : ""}</span>)}
              {heat.map((row, d) => [<span key={`l${d}`} className="text-[11px] text-muted-foreground">{t(WEEK[d])}</span>,
                ...row.map((v, h) => <span key={`${d}-${h}`} title={`${t(WEEK[d])} ${h}:00 — ${val(heatMetric, v)}`} className="aspect-square rounded-[3px]"
                  style={{ background: v ? `color-mix(in srgb, var(--chart-1) ${Math.round(15 + (85 * v) / heatMax)}%, transparent)` : "var(--muted)" }} />)])}
            </div></div>)}
        </ChartCard>
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        {top(proj.data, "project", t("Loyihalar bo'yicha"), t("Claude Code ishlagan papka nomi bo'yicha (backend/frontend kabi oxirlar birlashtiriladi)"), FolderKanban)}
        {top(tool.data, "tool", t("Nimaga sarflanyapti"), t("Claude Code sarfi ish turi bo'yicha: oddiy suhbat, subagentlar, skill, MCP va plaginlar"), ListTree,
          <details className="mt-3 rounded-lg border bg-muted/30 px-3 py-2 text-xs">
            <summary className="cursor-pointer font-medium">{t("Bu nima? — har tur nimani o'z ichiga oladi")}</summary>
            <dl className="mt-2 grid gap-1.5">{TOOL_HINTS.map(([id, name, hint]) => <div key={id}><dt className="font-medium">{t(name)}</dt><dd className="text-muted-foreground">{t(hint)}</dd></div>)}</dl>
          </details>)}
      </div>

      {admin && <div className="mt-6"><PeoplePanel onOpen={setProf} /></div>}

      {admin && <div className="mt-6"><Planning /></div>}

      <div className="mt-6">
        {devices.isPending ? <Skeleton className="h-48" /> : <DevicesTable devices={devices.data ?? []} admin={admin} onAnalyze={analyze} onRevoke={(d) => void revoke(d)}
          onDetails={(d) => setProf(admin ? { device: d.id, title: `${d.hostname}${d.owner ? ` · ${d.owner.full_name}` : ""}` } : { me: true, device: d.id, title: d.hostname })}
          onOwner={(o) => setProf({ owner: o.id, title: o.full_name })} />}
      </div>
      <ProfileSheet target={prof} onClose={() => setProf(null)} />
      {admin && <AddAccount open={addAcc} onOpenChange={setAddAcc} />}
      <EnrollDialog open={enroll} onOpenChange={setEnroll} scope={scope} mine={devices.data ?? []} />
      <div className="h-6" />
    </Page>
  );
}
