"use client";

import { useQuery } from "@tanstack/react-query";
import { AppWindow, Apple, Blocks, Gauge, CalendarClock, Circle, FolderGit2, MonitorSmartphone, Plug, Puzzle, Search, Server, Settings2, Sparkles, SquareTerminal, UserRound } from "lucide-react";
import { useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { CHART, SERIES, axisProps, tooltipStyle } from "@/components/charts/chart-kit";

import { EmptyState } from "@/components/common/page";
import { Badge } from "@/components/ui/badge";
import { diagIssue, type Diag } from "./diag";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api } from "@/lib/api/client";
import { fmtNum } from "@/lib/format";
import { cn } from "@/lib/utils";

import { useT } from "./i18n";

/* eslint-disable @typescript-eslint/no-explicit-any -- inventar bo'limlari agentdan erkin JSON bo'lib keladi */
type Inv = Record<string, any>;
type MiniU = { new_tokens: number; cache_read: number; requests: number; cost_usd: number };
interface PDevice { status: string; usage: { d1?: MiniU; d7?: MiniU; d30?: MiniU } | null; spark: number[]; last_use: string | null; id: number; hostname: string; os_user: string; os: string; platform: string; model: string; agent_version: string; last_seen_at: string | null; diag?: Diag | null;
  owner: { full_name: string; email: string; telegram: string } | null; account: { email: string } | null; inventory: Inv; inventory_changed: Record<string, string>; inventory_at: string | null }
interface PSession { id: string; device: number; account: string | null; project: string; entrypoint: string; first_at: string; last_at: string; requests: number;
  new_tokens: number; cache_read: number; cost_usd: number; models: Record<string, number>; tools: Record<string, number> }
interface PAccount { id: number; email: string; plan?: string; org_type: string; rate_tier: string; usage_breakdown: { key: string; percent: number; of_limit: number }[] | null;
  limits: { pct?: number | null; pct_source?: string | null; resets_at?: string; start?: string; known: boolean; used_usd?: number; new_tokens?: number; limit_usd?: number | null;
    real_pct?: number | null; real_at?: string | null; five_pct?: number | null; five_resets_at?: string | null; runs_out_at?: string | null; before_reset?: boolean };
  week_devices?: { device: number; hostname: string | null; mine: boolean; cost_usd: number; new_tokens: number; requests: number }[] }
/** Claude desktop ilovasi sessiyasi (agent 1.5.0). Token / $ — shu sessiyaning Claude Code logidan (bo'lmasa null). */
interface PDesk { id: string; device: number; account: string | null; kind: string; title: string; model: string; effort: string; project: string; created: number; last: number;
  turns: number; sched: string; archived: boolean; mode: string; error: string; error_at: number; crashes: number; status: string; needs: boolean; chrome: boolean;
  remote: boolean; spawned: boolean; side: boolean; app: string; cli_ver: string; conn_used: { name: string; calls: number }[] | null; artifacts: string[] | null;
  cu_apps: string[] | null; requests: number | null; new_tokens: number | null; cost_usd: number | null }
interface Profile { devices: PDevice[]; sessions: PSession[]; accounts: PAccount[]; desktop?: PDesk[] }
export interface PersonRow { key: number | "none"; owner: { id: number; full_name: string; email: string; telegram: string } | null; devices: { id: number; hostname: string; online: boolean; revoked?: boolean }[];
  accounts: string[]; live: number; sessions_7d: number; desktop_7d?: number; skills: number; plugins: number; mcp: number; scheduled: number; last_seen: string | null;
  week: { new_tokens: number; cache_read: number; requests: number; cost_usd: number } }

/** Kim / nima: admin — xodim (owner) yoki qurilma; me — o'zi. */
export type ProfileTarget = { owner?: number | "none"; device?: number; me?: boolean; title: string };

const M = (n: number) => (n >= 1e9 ? `${fmtNum(n / 1e9, 2)}B` : n >= 1e6 ? `${fmtNum(n / 1e6, 1)}M` : n >= 1e3 ? `${fmtNum(n / 1e3, 1)}K` : fmtNum(n));
const USD = (n: number) => `$${fmtNum(n, n < 10 ? 2 : 0)}`;
const p2 = (n: number) => String(n).padStart(2, "0");
function dt(v: string | number | null | undefined) {
  if (v == null || v === "") return "—";
  const d = new Date(typeof v === "number" ? v : v);
  if (Number.isNaN(d.getTime())) return "—";
  return `${p2(d.getDate())}.${p2(d.getMonth() + 1)} ${p2(d.getHours())}:${p2(d.getMinutes())}`;
}
const ENTRY: Record<string, string> = { "claude-desktop": "Desktop", "claude-vscode": "VS Code", cli: "CLI", "sdk-ts": "SDK", "sdk-py": "SDK" };

function useProfile(target: ProfileTarget | null) {
  return useQuery({
    queryKey: ["aiu", "profile", target?.me ? "me" : target?.owner ?? target?.device],
    queryFn: async () => {
      const q = target?.device ? `device=${target.device}` : target?.owner != null ? `owner=${target.owner}` : "";
      return (await api.get<Profile>(target?.me ? `aiusage/me/profile/${target.device ? `?device=${target.device}` : ""}` : `aiusage/profile/?${q}`)).data;
    },
    enabled: !!target,
    refetchInterval: 30_000,
  });
}

/** Bir nechta qurilmaning bo'limini birlashtiradi (har elementga qurilma nomi). */
function merged(devs: PDevice[], key: string): any[] {
  return devs.flatMap((d) => (Array.isArray(d.inventory?.[key]) ? d.inventory[key].map((x: any) => ({ ...x, _dev: d.hostname })) : []));
}

function Filter({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const t = useT();
  return <div className="relative mb-3"><Search className="absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-muted-foreground" />
    <Input value={value} onChange={(e) => onChange(e.target.value)} placeholder={t("Qidirish")} className="h-8 pl-8 text-xs" /></div>;
}

function Table({ head, rows, empty }: { head: string[]; rows: React.ReactNode[][]; empty: string }) {
  const t = useT();
  if (!rows.length) return <p className="py-8 text-center text-sm text-muted-foreground">{t(empty)}</p>;
  return (
    <div className="overflow-x-auto rounded-lg border"><table className="w-full text-sm">
      <thead><tr className="border-b bg-muted/40 text-left text-[11px] uppercase tracking-wide text-muted-foreground">{head.map((h, i) => <th key={i} className="px-3 py-2 font-medium">{h && t(h)}</th>)}</tr></thead>
      <tbody>{rows.map((r, i) => <tr key={i} className="border-b align-top last:border-0">{r.map((c, j) => <td key={j} className="px-3 py-2">{c}</td>)}</tr>)}</tbody>
    </table></div>
  );
}

function Kv({ k, v }: { k: string; v: React.ReactNode }) {
  const t = useT();
  return <div className="flex justify-between gap-3 border-b py-1.5 text-sm last:border-0"><span className="text-muted-foreground">{t(k)}</span><span className="text-right font-medium">{v || "—"}</span></div>;
}

type AStep = "hour" | "day" | "week";
type AGroup = "device" | "model" | "account" | "project" | "tool";
type AMetric = "new_tokens" | "cost_usd" | "requests";
interface An { buckets: string[]; step: AStep; series: { key: string | number | null; label: string | number | null; new_tokens: number; cost_usd: number; requests: number }[];
  data: Record<string, number[]>; total: { new_tokens: number; cost_usd: number; requests: number; cache_read: number }; prev: { new_tokens: number; cost_usd: number; requests: number } }
const DAYS: Record<string, number> = { "24h": 1, "7d": 7, "30d": 30, "90d": 90 };

function Seg<V extends string>({ v, set, items }: { v: V; set: (x: V) => void; items: [V, string][] }) {
  const t = useT();
  return <div className="inline-flex rounded-lg bg-muted p-0.5">{items.map(([k, l]) => (
    <button key={k} type="button" onClick={() => set(k)} className={cn("rounded-md px-2.5 py-1 text-xs", v === k ? "bg-background font-medium shadow-sm" : "text-muted-foreground")}>{t(l)}</button>))}</div>;
}

/** Xodim / qurilma bo'yicha erkin analitika: davr, qadam (soat / kun / hafta), guruh, ko'rsatkich. */
function ProfileAnalytics({ target }: { target: ProfileTarget }) {
  const t = useT();
  const [range, setRange] = useState("30d");
  const [step, setStep] = useState<AStep>("day");
  const [group, setGroup] = useState<AGroup>("device");
  const [metric, setMetric] = useState<AMetric>("new_tokens");
  const st: AStep = range === "24h" ? "hour" : step === "hour" && DAYS[range] > 31 ? "day" : step;
  const q = useQuery({
    queryKey: ["aiu", "profile-an", target.me ? "me" : target.owner ?? "", target.device ?? "", range, st, group, metric],
    queryFn: async () => {
      const from = new Date(Date.now() - DAYS[range] * 86400_000).toISOString();
      const ps = new URLSearchParams({ from, step: st, group, metric });
      if (target.device) ps.set("device", String(target.device));
      if (!target.me && target.owner != null) ps.set("owner", String(target.owner));
      return (await api.get<An>(`aiusage/${target.me ? "me/" : ""}analytics/?${ps}`)).data;
    },
    refetchInterval: 60_000,
    placeholderData: (p) => p,
  });
  const A = q.data;
  const fmt = (n: number) => (metric === "cost_usd" ? USD(n) : M(n));
  const rows = useMemo(() => !A ? [] : A.buckets.map((b, i) => {
    const r: Record<string, string | number> = { b: A.step === "hour" ? `${b.slice(8, 10)}.${b.slice(5, 7)} ${b.slice(11, 13)}h` : `${b.slice(8, 10)}.${b.slice(5, 7)}` };
    for (const k of Object.keys(A.data)) r[k] = A.data[k][i];
    return r;
  }), [A]);
  const keys = useMemo(() => !A ? [] : Object.keys(A.data).map((k) => ({ id: k, name: k === "__other" ? t("boshqa") : String(A.series.find((s) => String(s.key) === k)?.label ?? (k === "null" ? t("(noma'lum)") : k)).replace(/^claude-/, "") })), [A, t]);
  const delta = (c: number, p: number) => (p ? Math.round(((c - p) / p) * 100) : null);
  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <Seg v={range} set={setRange} items={[["24h", "24 soat"], ["7d", "7 kun"], ["30d", "30 kun"], ["90d", "90 kun"]]} />
        {range !== "24h" && <Seg v={step} set={setStep} items={[["hour", "Soat"], ["day", "Kun"], ["week", "Hafta"]]} />}
        <Seg v={group} set={setGroup} items={[["device", "Qurilma"], ["model", "Model"], ["account", "Akkaunt"], ["project", "Loyiha"], ["tool", "Vosita"]]} />
        <Seg v={metric} set={setMetric} items={[["new_tokens", "Yangi token"], ["cost_usd", "$"], ["requests", "So'rov"]]} />
      </div>
      {!A ? <Skeleton className="h-64" /> : (<>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {([["Yangi token", M(A.total.new_tokens), delta(A.total.new_tokens, A.prev.new_tokens)], ["API narxi", USD(A.total.cost_usd), delta(A.total.cost_usd, A.prev.cost_usd)],
            ["So'rovlar", fmtNum(A.total.requests), delta(A.total.requests, A.prev.requests)], ["Kesh o'qish", M(A.total.cache_read), null]] as const).map(([l, v, d]) => (
            <Card key={l} className="gap-0.5 px-3 py-2.5"><div className="text-[11px] text-muted-foreground">{t(l)}</div><div className="font-mono text-base font-semibold">{v}</div>
              {d != null && <div className={cn("text-[11px]", d > 0 ? "text-warning" : "text-success")}>{d > 0 ? "+" : ""}{d}% {t("oldingi davrga")}</div>}</Card>))}
        </div>
        {!A.total.requests ? <p className="py-10 text-center text-sm text-muted-foreground">{t("Bu davrda ma'lumot yo'q")}</p> : (
          <div className={cn("h-64", q.isFetching && "opacity-70")}><ResponsiveContainer width="100%" height="100%">
            <BarChart data={rows} margin={{ left: -4, right: 4, top: 4 }}>
              <CartesianGrid vertical={false} stroke={CHART.grid} /><XAxis dataKey="b" {...axisProps} minTickGap={16} /><YAxis {...axisProps} tickFormatter={(v) => fmt(Number(v))} width={60} />
              <Tooltip {...tooltipStyle} formatter={(v) => fmt(Number(v))} /><Legend wrapperStyle={{ fontSize: 11 }} />
              {keys.map((k, i) => <Bar key={k.id} dataKey={k.id} name={k.name} stackId="a" fill={SERIES[i % SERIES.length]} isAnimationActive={false} />)}
            </BarChart>
          </ResponsiveContainer></div>)}
        {A.series.length > 0 && <Table head={["", "Yangi token", "$", "So'rov", "Ulush"]} empty="" rows={A.series.slice(0, 12).map((x, i) => [
          <span key="n" className="flex items-center gap-2"><span className="size-2 shrink-0 rounded-full" style={{ background: SERIES[i % SERIES.length] }} />{String(x.label ?? t("(noma'lum)")).replace(/^claude-/, "")}</span>,
          <span key="a" className="font-mono text-xs">{M(x.new_tokens)}</span>, <span key="b" className="font-mono text-xs">{USD(x.cost_usd)}</span>, <span key="c" className="font-mono text-xs">{fmtNum(x.requests)}</span>,
          <span key="d" className="font-mono text-xs">{A.total[metric] ? `${fmtNum((x[metric] / A.total[metric]) * 100, 1)}%` : "—"}</span>])} />}
      </>)}
    </div>
  );
}

/** Akkaunt: haqiqiy / kalibrlangan haftalik foiz, sarf va limit ($), qaysi qurilmadan qancha — jami akkaunt sarfiga teng. */
function AccountWeek({ a }: { a: PAccount }) {
  const t = useT();
  const w = a.limits;
  const pct = w.pct ?? null;
  const sum = (a.week_devices ?? []).reduce((s, x) => s + x.cost_usd, 0);
  return (
    <Card className="gap-3 p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="flex items-center gap-2 font-medium"><Gauge className="size-4 text-primary" />{a.email}</span>
        <span className="text-xs text-muted-foreground">{[a.plan && a.plan.toUpperCase(), a.org_type, a.rate_tier].filter(Boolean).join(" · ")}</span>
      </div>
      {!w.known ? <p className="text-xs text-muted-foreground">{t("Haftalik foiz hali noma'lum: agent 1.3.0 Claude Code saqlagan haqiqiy foizni yuboradi.")}</p> : (<>
        <div>
          <div className="mb-1 flex items-baseline justify-between text-sm"><span className="font-mono text-2xl font-semibold">{pct != null ? `${fmtNum(pct, 1)}%` : "—"}</span>
            <span className="text-xs text-muted-foreground">{w.pct_source === "real" ? t("haqiqiy (Claude)") : w.pct_source === "calibrated" ? t("haqiqiy foizdan hisoblangan") : ""} · {t("yangilanadi")} {dt(w.resets_at)}</span></div>
          <div className="h-2 overflow-hidden rounded-full bg-muted"><div className={cn("h-full rounded-full", (pct ?? 0) >= 90 ? "bg-destructive" : (pct ?? 0) >= 70 ? "bg-warning" : "bg-primary")} style={{ width: `${Math.min(100, pct ?? 0)}%` }} /></div>
        </div>
        <div className="grid grid-cols-2 gap-x-6 sm:grid-cols-4">
          <Kv k="Hafta sarfi" v={USD(w.used_usd ?? 0)} /><Kv k="Hafta limiti ≈" v={w.limit_usd ? USD(w.limit_usd) : "—"} />
          <Kv k="Yangi token" v={M(w.new_tokens ?? 0)} /><Kv k="5 soatlik" v={w.five_pct != null ? `${fmtNum(w.five_pct)}%` : "—"} />
        </div>
        <p className="text-[11px] text-muted-foreground">{t("Oxirgi haqiqiy foiz: {p}% ({at}). Limit ($) shu haqiqiy foiz va shu haftadagi jami sarfdan kalibrlanadi; oradagi foiz sarf bo'yicha hisoblanadi.", { p: w.real_pct != null ? fmtNum(w.real_pct, 1) : "—", at: dt(w.real_at) })}
          {w.before_reset && <span className="text-warning"> {t("Shu sur'atda limit {d} da tugaydi.", { d: dt(w.runs_out_at) })}</span>}</p>
        {a.usage_breakdown && <div className="flex flex-wrap gap-1.5">{a.usage_breakdown.filter((x) => x.percent).map((x) => <Badge key={x.key} variant="outline">{t(x.key)}: {fmtNum(x.percent)}% · {t("limitdan")} {fmtNum(x.of_limit)}%</Badge>)}</div>}
        {!!a.week_devices?.length && <Table head={["Shu haftada qurilmalar", "Yangi token", "$", "So'rov", "Ulush"]} empty="" rows={[...a.week_devices.map((x) => [
          <span key="h" className={cn(!x.mine && "text-muted-foreground")}>{x.hostname ?? t("boshqa qurilma")}</span>, <span key="n" className="font-mono text-xs">{M(x.new_tokens)}</span>,
          <span key="c" className="font-mono text-xs">{USD(x.cost_usd)}</span>, <span key="r" className="font-mono text-xs">{fmtNum(x.requests)}</span>,
          <span key="s" className="font-mono text-xs">{sum ? `${fmtNum((x.cost_usd / sum) * 100, 1)}%` : "—"}</span>]),
          [<span key="t" className="font-semibold">{t("Akkaunt jami")}</span>, <span key="n" className="font-mono text-xs font-semibold">{M(w.new_tokens ?? 0)}</span>,
            <span key="c" className="font-mono text-xs font-semibold">{USD(sum)}</span>, "", <span key="p" className="font-mono text-xs font-semibold">{pct != null ? `${fmtNum(pct, 1)}%` : ""}</span>]]} />}
      </>)}
    </Card>
  );
}

const DSTATUS: Record<string, string> = { completed: "bajarildi", review_ready: "ko'rib chiqishga tayyor", blocked: "to'xtab qolgan" };
type DKind = "all" | "manual" | "sched" | "err";
type DAgg = { n: number; turns: number; cost: number; last: number; err: number };

/** Claude desktop ilovasi: ilova sozlamalari va sessiyalar (sarlavha, model, turn, rejalashtirilgan vazifa, xato / limit). */
function DesktopTab({ devs, rows, multi }: { devs: PDevice[]; rows: PDesk[]; multi: boolean }) {
  const t = useT();
  const [f, setF] = useState("");
  const [kind, setKind] = useState<DKind>("all");
  const apps = devs.filter((d) => d.inventory?.desktop);
  if (!apps.length && !rows.length) return <p className="py-8 text-center text-sm text-muted-foreground">{t("Claude ilovasi ma'lumoti yo'q: agent 1.5.0 dan keladi (ilova o'rnatilmagan bo'lishi ham mumkin).")}</p>;
  const turns = rows.reduce((s, x) => s + (x.turns || 0), 0);
  const nSched = rows.filter((x) => x.sched).length;
  const isErr = (x: PDesk) => !!(x.error || x.crashes);
  const nErr = rows.filter(isErr).length;
  const cost = rows.reduce((s, x) => s + (x.cost_usd || 0), 0);
  const group = (key: (x: PDesk) => string) => {
    const m = new Map<string, DAgg>();
    rows.forEach((x) => { const k = key(x) || "—"; const g = m.get(k) ?? { n: 0, turns: 0, cost: 0, last: 0, err: 0 };
      g.n += 1; g.turns += x.turns || 0; g.cost += x.cost_usd || 0; g.last = Math.max(g.last, x.last || 0); if (isErr(x)) g.err += 1; m.set(k, g); });
    return [...m.entries()].sort((a, b) => b[1].n - a[1].n);
  };
  const byModel = group((x) => [x.model.replace(/^claude-/, ""), x.effort].filter(Boolean).join(" · "));
  const bySched = group((x) => x.sched).filter(([k]) => k !== "—");
  const conn = new Map<string, number>();
  rows.forEach((x) => (x.conn_used ?? []).forEach((c) => conn.set(c.name, (conn.get(c.name) ?? 0) + (c.calls || 0))));
  const shown = rows.filter((x) => (kind === "all" || (kind === "sched" ? !!x.sched : kind === "manual" ? !x.sched : isErr(x)))
    && (!f || JSON.stringify(x).toLowerCase().includes(f.toLowerCase())));
  const multiAcc = new Set(rows.map((x) => x.account).filter(Boolean)).size > 1;
  const yes = (v: unknown) => (v == null ? "—" : v ? "✓" : "✗");
  const aggTable = (head: string, list: [string, DAgg][]) => (
    <Table head={[head, "Sessiya", "Turn", "$", "Oxirgi", "Xato"]} empty="Yo'q" rows={list.slice(0, 12).map(([k, g]) => [<span key="k" className="font-medium">{k}</span>,
      <span key="n" className="font-mono text-xs">{g.n}</span>, <span key="t" className="font-mono text-xs">{fmtNum(g.turns)}</span>, <span key="c" className="font-mono text-xs">{g.cost ? USD(g.cost) : "—"}</span>,
      <span key="l" className="text-xs">{dt(g.last)}</span>, <span key="e" className={cn("font-mono text-xs", g.err && "text-warning")}>{g.err || "—"}</span>])} />
  );
  return (
    <div className="grid gap-4">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
        {([["Sessiya (30 kun)", fmtNum(rows.length)], ["Turn", fmtNum(turns)], ["Rejalashtirilgan", fmtNum(nSched)], ["Xato / limit", fmtNum(nErr)], ["$ (Claude Code logi)", USD(cost)]] as const).map(([l, v]) => (
          <Card key={l} className="gap-1 px-4 py-3"><div className="text-[11px] text-muted-foreground">{t(l)}</div><div className="font-mono text-lg font-semibold">{v}</div></Card>))}
      </div>
      {apps.map((d) => {
        const a = d.inventory.desktop ?? {}, pr = a.prefs ?? {};
        const cli = rows.find((x) => x.device === d.id && x.cli_ver)?.cli_ver;
        return (
          <Card key={d.id} className="gap-2 p-4">
            <div className="flex items-center gap-2 font-medium"><AppWindow className="size-4" />{t("Claude ilovasi")}{multi ? ` · ${d.hostname}` : ""}</div>
            <div className="grid gap-x-6 sm:grid-cols-2">
              <div>
                <Kv k="Ilova versiyasi" v={a.version} /><Kv k="Ichidagi Claude Code" v={cli} /><Kv k="Til" v={a.locale} />
                <Kv k="Birinchi ishga tushgan" v={dt(a.first_launch)} /><Kv k="Remote Control" v={a.remote_control ? `✓ (${a.remote_control})` : "—"} />
                <Kv k="Rejalashtirilgan vazifalar (Code / Cowork)" v={`${yes(pr.ccdScheduledTasksEnabled)} / ${yes(pr.coworkScheduledTasksEnabled)}`} />
              </div>
              <div>
                <Kv k="Cowork: brauzer / web qidiruv" v={`${yes(pr.coworkBrowserToolsEnabled)} / ${yes(pr.coworkWebSearchEnabled)}`} />
                <Kv k="Ishonchli papkalar" v={fmtNum(a.trusted_folders ?? 0)} /><Kv k="Yon eslatmalar" v={fmtNum(a.side_notes ?? 0)} />
                <Kv k="Masofaviy sessiya joylari" v={fmtNum(a.remote_spaces ?? 0)} />
                <Kv k="Artifact ilovalari" v={(a.artifact_apps ?? []).join(", ")} />
              </div>
            </div>
            {!!(a.connectors ?? []).length && <div className="flex flex-wrap items-center gap-1.5 text-xs"><span className="text-muted-foreground">{t("Ulangan connector'lar")}:</span>
              {(a.connectors as string[]).map((n) => <Badge key={n} variant="secondary">{n}</Badge>)}</div>}
            {!!(a.scheduled ?? []).length && <Kv k="Cowork rejalashtirilgan vazifalari" v={(a.scheduled as { name: string; schedule: string }[]).map((s) => [s.name, s.schedule].filter(Boolean).join(" — ")).join(", ")} />}
          </Card>
        );
      })}
      <div className="grid gap-4">
        <div><h4 className="mb-2 text-sm font-semibold">{t("Model bo'yicha")}</h4>{aggTable("Model", byModel)}</div>
        <div><h4 className="mb-2 flex items-center gap-2 text-sm font-semibold"><CalendarClock className="size-4" />{t("Rejalashtirilgan vazifa ishga tushishlari")}</h4>{aggTable("Vazifa", bySched)}</div>
      </div>
      {!!conn.size && <div className="flex flex-wrap items-center gap-1.5 text-xs"><span className="text-muted-foreground">{t("Ishlatilgan connector'lar")}:</span>
        {[...conn.entries()].sort((a, b) => b[1] - a[1]).map(([k, v]) => <Badge key={k} variant="outline">{k} · {v}</Badge>)}</div>}
      <div>
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2"><h4 className="text-sm font-semibold">{t("Ilovadagi sessiyalar")}</h4>
          <Seg v={kind} set={setKind} items={[["all", "Hammasi"], ["manual", "Qo'lda"], ["sched", "Rejalashtirilgan"], ["err", "Xato / limit"]]} /></div>
        <Filter value={f} onChange={setF} />
        <Table head={["Sessiya", "Model", "Turn", "Vaqt", "Holat", "Token / $"]} empty="Sessiya yo'q"
          rows={shown.slice(0, 200).map((x) => [
            <div key="s" className="max-w-80"><div className="line-clamp-2 font-medium">{x.title || x.id}</div>
              <div className="mt-0.5 flex flex-wrap gap-1 text-[11px] text-muted-foreground">
                <span>{x.project || "—"}</span>
                {x.sched && <Badge variant="outline" className="px-1 py-0 text-[10px]"><CalendarClock className="size-3" />{x.sched}</Badge>}
                {x.side && <Badge variant="outline" className="px-1 py-0 text-[10px]">{t("yon sessiya")}</Badge>}
                {x.remote && <Badge variant="outline" className="px-1 py-0 text-[10px]">{t("telefondan")}</Badge>}
                {x.chrome && <Badge variant="outline" className="px-1 py-0 text-[10px]">Chrome</Badge>}
                {!!x.cu_apps?.length && <Badge variant="outline" className="px-1 py-0 text-[10px]" title={x.cu_apps.join(", ")}>{t("kompyuter boshqaruvi")}</Badge>}
                {!!x.artifacts?.length && <Badge variant="outline" className="px-1 py-0 text-[10px]" title={x.artifacts.join(", ")}>{t("artifact")} · {x.artifacts.length}</Badge>}
                {x.archived && <Badge variant="outline" className="px-1 py-0 text-[10px]">{t("arxivda")}</Badge>}
                {(multi || multiAcc) && <span>{[multi ? devs.find((d) => d.id === x.device)?.hostname : "", multiAcc ? x.account : ""].filter(Boolean).join(" · ")}</span>}
              </div></div>,
            <span key="m" className="whitespace-nowrap text-xs">{x.model.replace(/^claude-/, "")}{x.effort && <div className="text-muted-foreground">{x.effort}</div>}</span>,
            <span key="t" className="font-mono text-xs">{fmtNum(x.turns || 0)}</span>,
            <span key="v" className="whitespace-nowrap text-xs">{dt(x.created)} → {dt(x.last)}</span>,
            isErr(x) ? <Badge key="h" variant="outline" className="border-warning/50 text-[10px] text-warning" title={x.error}>{/limit/i.test(x.error) ? t("limit tugagan") : t("xato")}</Badge>
              : <span key="h" className="text-xs">{x.status ? t(DSTATUS[x.status] ?? x.status) : "—"}{x.needs && <div className="text-warning">{t("javob kutmoqda")}</div>}</span>,
            <span key="c" className="font-mono text-xs">{x.new_tokens != null ? <>{M(x.new_tokens)}<div className="text-muted-foreground">{USD(x.cost_usd ?? 0)}</div></> : "—"}</span>])} />
      </div>
    </div>
  );
}

export function ProfileSheet({ target, onClose }: { target: ProfileTarget | null; onClose: () => void }) {
  const t = useT();
  const q = useProfile(target);
  const [f, setF] = useState("");
  const devs = useMemo(() => q.data?.devices ?? [], [q.data]);
  const multi = devs.length > 1;
  const has = (s: string) => (x: any) => !f || JSON.stringify(x).toLowerCase().includes(f.toLowerCase()) || s === "";
  const live = merged(devs, "live").filter((x) => x.alive).sort((a, b) => (b.updated_at ?? 0) - (a.updated_at ?? 0));
  const skills = merged(devs, "skills").filter(has("")).sort((a, b) => (b.uses ?? 0) - (a.uses ?? 0) || String(a.name).localeCompare(String(b.name)));
  const plugins = merged(devs, "plugins").filter(has("")).sort((a, b) => (b.last_used ?? 0) - (a.last_used ?? 0));
  const mcp = merged(devs, "mcp").filter(has(""));
  const sched = merged(devs, "scheduled");
  const projects = merged(devs, "projects");
  const hooks = merged(devs, "hooks");
  const agents = merged(devs, "agents");
  const commands = merged(devs, "commands");
  const sessions = (q.data?.sessions ?? []).filter(has(""));
  const devName = (id: number) => devs.find((d) => d.id === id)?.hostname ?? `#${id}`;
  const usedSkills = skills.filter((s) => s.uses > 0).length;

  return (
    <Sheet open={!!target} onOpenChange={(v) => { if (!v) { onClose(); setF(""); } }}>
      <SheetContent side="right" className="gap-0 overflow-y-auto p-0 data-[side=right]:w-full data-[side=right]:sm:max-w-3xl">
        <SheetHeader className="border-b p-5">
          <SheetTitle className="flex items-center gap-2"><UserRound className="size-5 text-primary" />{target?.title}</SheetTitle>
          <SheetDescription>{t("Claude muhiti: qurilmalar, akkauntlar, sessiyalar, skill, plugin, MCP, vazifalar. Har 30 soniyada yangilanadi; agent faqat o'zgarganini yuboradi.")}</SheetDescription>
        </SheetHeader>
        {!q.data ? <div className="grid gap-3 p-5"><Skeleton className="h-24" /><Skeleton className="h-64" /></div> : !devs.length ? <div className="p-5"><EmptyState icon={MonitorSmartphone} title={t("Qurilma yo'q")} /></div> : (
          <div className="p-5">
            <div className="mb-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
              {([["Ochiq sessiya", live.length, Circle], ["Sessiya (30 kun)", q.data.sessions.length, SquareTerminal], ["Skill (ishlatilgan)", `${usedSkills}/${skills.length}`, Sparkles], ["MCP / plugin", `${mcp.length} / ${plugins.length}`, Plug]] as const).map(([l, v, I]) => (
                <Card key={l} className="gap-1 px-4 py-3"><div className="flex items-center gap-1.5 text-[11px] text-muted-foreground"><I className="size-3.5" />{t(l)}</div><div className="font-mono text-lg font-semibold">{v}</div></Card>
              ))}
            </div>
            <Tabs defaultValue="analytics">
              <TabsList className="mb-3 flex h-auto flex-wrap">
                {[["analytics", "Analitika"], ["overview", "Umumiy"], ["sessions", "Sessiyalar"], ["desktop", "Claude ilovasi"], ["skills", "Skillar"], ["plugins", "Pluginlar"], ["mcp", "MCP"], ["tasks", "Vazifalar"], ["projects", "Loyihalar"]].map(([k, l]) => <TabsTrigger key={k} value={k} className="text-xs">{t(l)}</TabsTrigger>)}
              </TabsList>
              <TabsContent value="analytics" className="grid gap-4">
                {target && <ProfileAnalytics target={target} />}
                {q.data.accounts.map((a) => <AccountWeek key={a.id} a={a} />)}
              </TabsContent>
              <TabsContent value="overview" className="grid gap-3">
                {devs.map((d) => {
                  const c = d.inventory?.claude ?? {};
                  const s = d.inventory?.settings ?? {};
                  return (
                    <Card key={d.id} className="gap-2 p-4">
                      <div className="flex items-center gap-2 font-medium">{d.platform === "mac" ? <Apple className="size-4" /> : <MonitorSmartphone className="size-4" />}{d.hostname}<span className="text-xs font-normal text-muted-foreground">/ {d.os_user} · {d.os}</span>{d.status === "revoked" && <Badge variant="outline" className="border-warning/50 text-[10px] text-warning">{t("bloklangan — tarix saqlanadi")}</Badge>}</div>
                      {d.usage && <div className="grid grid-cols-3 gap-2 rounded-lg bg-muted/40 p-2 text-center">{(["d1", "d7", "d30"] as const).map((k) => (
                        <div key={k}><div className="text-[11px] text-muted-foreground">{t(k === "d1" ? "24 soat" : k === "d7" ? "7 kun" : "30 kun")}</div>
                          <div className="font-mono text-sm font-semibold">{M(d.usage?.[k]?.new_tokens ?? 0)}</div><div className="font-mono text-[11px] text-muted-foreground">{USD(d.usage?.[k]?.cost_usd ?? 0)}</div></div>))}</div>}
                      <div className="grid gap-x-6 sm:grid-cols-2">
                        <div>
                          <Kv k="Claude Code versiyasi" v={c.version} /><Kv k="Agent" v={d.agent_version && <span className={cn(d.agent_version < "1.3.0" && "text-warning")}>v{d.agent_version}{d.agent_version < "1.3.0" ? ` · ${t("o'rnatishni qayta ishga tushiring")}` : ""}</span>} />
                          {(() => { const x = diagIssue(d.diag); return x && <Kv k="Holat" v={<span className="text-warning">{t(x.key, x.vars)}</span>} />; })()}
                          <Kv k="Hozirgi akkaunt" v={c.email || d.account?.email} /><Kv k="Tashkilot" v={c.organization} />
                          <Kv k="Tarif turi / daraja" v={[c.organization_type, c.user_tier || c.rate_tier].filter(Boolean).join(" · ")} />
                          <Kv k="Rol / to'lov" v={[c.role, c.billing].filter(Boolean).join(" · ")} />
                        </div>
                        <div>
                          <Kv k="Ishlatilgan akkauntlar" v={(c.accounts_seen ?? []).join(", ")} /><Kv k="Birinchi ishga tushgan" v={dt(c.first_start)} />
                          <Kv k="Model / ruxsat rejimi" v={[s.model, s.permission_mode].filter(Boolean).join(" · ")} />
                          <Kv k="Telemetriya / status satri" v={`${s.telemetry ? "✓" : "—"} / ${s.status_line ? "✓" : "—"}`} />
                          <Kv k="Oxirgi signal" v={dt(d.last_seen_at)} /><Kv k="Muhit yangilangan" v={dt(d.inventory_at)} />
                        </div>
                      </div>
                    </Card>
                  );
                })}
              </TabsContent>
              <TabsContent value="sessions">
                <h4 className="mb-2 flex items-center gap-2 text-sm font-semibold"><span className="size-2 animate-pulse rounded-full bg-success" />{t("Hozir ochiq")} ({live.length})</h4>
                <Table head={["Sessiya", "Loyiha", "Qayerda", "Holat", "Boshlangan", ...(multi ? ["Qurilma"] : [])]} empty="Ochiq sessiya yo'q"
                  rows={live.map((x) => [<span key="n" className="font-medium">{x.name || x.session.slice(0, 8)}</span>, x.project, ENTRY[x.entrypoint] ?? x.entrypoint,
                    <Badge key="s" variant="outline" className={cn(x.status === "busy" && "border-success/50 text-success")}>{x.status || "—"}</Badge>, dt(x.started_at), ...(multi ? [x._dev] : [])])} />
                <h4 className="mb-2 mt-5 text-sm font-semibold">{t("Sessiyalar tarixi (30 kun)")}</h4>
                <Filter value={f} onChange={setF} />
                <Table head={["Loyiha", "Akkaunt", "Qayerda", "Vaqt", "So'rov", "Yangi token", "$", "Nimaga"]} empty="Hali sessiya yo'q (agent 1.3.0 dan keladi)"
                  rows={sessions.slice(0, 150).map((x) => [<div key="p"><div className="font-medium">{x.project || "—"}</div>{multi && <div className="text-[11px] text-muted-foreground">{devName(x.device)}</div>}</div>,
                    <span key="a" className="text-xs">{x.account ?? "—"}</span>, ENTRY[x.entrypoint] ?? x.entrypoint, <span key="t" className="whitespace-nowrap text-xs">{dt(x.first_at)} → {dt(x.last_at)}</span>,
                    <span key="r" className="font-mono text-xs">{fmtNum(x.requests)}</span>, <span key="nt" className="font-mono text-xs">{M(x.new_tokens)}</span>, <span key="c" className="font-mono text-xs">{USD(x.cost_usd)}</span>,
                    <span key="tl" className="text-[11px] text-muted-foreground">{Object.entries(x.tools).sort((a, b) => b[1] - a[1]).slice(0, 3).map(([k]) => (k === "chat" ? t("suhbat") : k)).join(", ")}</span>])} />
              </TabsContent>
              <TabsContent value="desktop">
                <DesktopTab devs={devs} rows={q.data.desktop ?? []} multi={multi} />
              </TabsContent>
              <TabsContent value="skills">
                <Filter value={f} onChange={setF} />
                <Table head={["Skill", "Manba", "Ishlatilgan", "Oxirgi", ...(multi ? ["Qurilma"] : [])]} empty="Skill yo'q"
                  rows={skills.slice(0, 300).map((x) => [<div key="n"><div className="font-medium">{x.name}</div>{x.description && <div className="line-clamp-2 text-[11px] text-muted-foreground">{x.description}</div>}</div>,
                    <Badge key="s" variant="outline">{t(x.source)}</Badge>, <span key="u" className={cn("font-mono text-xs", x.uses && "text-success")}>{x.uses ? `${x.uses}×` : "—"}</span>, <span key="l" className="text-xs">{dt(x.last_used)}</span>, ...(multi ? [x._dev] : [])])} />
              </TabsContent>
              <TabsContent value="plugins">
                <Filter value={f} onChange={setF} />
                <Table head={["Plugin", "Yoqilgan", "Ishlatilgan", "Oxirgi", ...(multi ? ["Qurilma"] : [])]} empty="Plugin yo'q"
                  rows={plugins.map((x) => [<span key="n" className="font-medium">{x.name}</span>, x.enabled == null ? "—" : x.enabled ? "✓" : "✗", <span key="u" className="font-mono text-xs">{x.uses || "—"}</span>, <span key="l" className="text-xs">{dt(x.last_used)}</span>, ...(multi ? [x._dev] : [])])} />
              </TabsContent>
              <TabsContent value="mcp">
                <Filter value={f} onChange={setF} />
                <Table head={["MCP server / connector", "Turi", "Qayerda", ...(multi ? ["Qurilma"] : [])]} empty="MCP yo'q"
                  rows={mcp.map((x) => [<span key="n" className="font-medium">{x.name}</span>, <Badge key="t" variant="outline">{x.type}</Badge>, <span key="s" className="text-xs">{x.scope}</span>, ...(multi ? [x._dev] : [])])} />
              </TabsContent>
              <TabsContent value="tasks" className="grid gap-4">
                <div><h4 className="mb-2 flex items-center gap-2 text-sm font-semibold"><CalendarClock className="size-4" />{t("Rejalashtirilgan vazifalar")} ({sched.length})</h4>
                  <Table head={["Nomi", "Tavsif"]} empty="Yo'q" rows={sched.map((x) => [<span key="n" className="font-medium">{x.name}</span>, <span key="d" className="text-xs text-muted-foreground">{x.description}</span>])} /></div>
                <div className="grid gap-3 sm:grid-cols-2">
                  {devs.map((d) => { const tk = d.inventory?.tasks ?? {}; return (
                    <Card key={d.id} className="gap-1 p-4"><div className="mb-1 text-sm font-semibold">{t("Vazifa ro'yxatlari")}{multi ? ` · ${d.hostname}` : ""}</div>
                      <Kv k="Ro'yxatlar" v={fmtNum(tk.lists ?? 0)} /><Kv k="Kutilmoqda" v={fmtNum(tk.pending ?? 0)} /><Kv k="Bajarilmoqda" v={fmtNum(tk.in_progress ?? 0)} /><Kv k="Bajarildi" v={fmtNum(tk.completed ?? 0)} /></Card>); })}
                  <Card className="gap-1 p-4"><div className="mb-1 flex items-center gap-2 text-sm font-semibold"><Settings2 className="size-4" />{t("Hook, agent, buyruq")}</div>
                    <Kv k="Hooklar" v={hooks.map((h) => `${h.event} (${h.count})`).join(", ")} />
                    <Kv k="Agentlar" v={agents.map((a) => a.name).join(", ")} /><Kv k="Buyruqlar" v={commands.map((a) => `/${a.name}`).join(", ")} /></Card>
                </div>
              </TabsContent>
              <TabsContent value="projects">
                <Table head={["Loyiha", "Ishonchli", ...(multi ? ["Qurilma"] : [])]} empty="Yo'q" rows={projects.map((x) => [<span key="n" className="flex items-center gap-2 font-medium"><FolderGit2 className="size-3.5 text-muted-foreground" />{x.name}</span>, x.trusted ? "✓" : "—", ...(multi ? [x._dev] : [])])} />
              </TabsContent>
            </Tabs>
          </div>
        )}
      </SheetContent>
    </Sheet>
  );
}

/* ------------------------------------------------------------------ xodimlar (administrator) */
export function PeoplePanel({ onOpen }: { onOpen: (t: ProfileTarget) => void }) {
  const t = useT();
  const q = useQuery({ queryKey: ["aiu", "people"], queryFn: async () => (await api.get<PersonRow[]>("aiusage/people/")).data, refetchInterval: 30_000 });
  return (
    <Card className="gap-0 overflow-hidden p-0">
      <div className="border-b p-4">
        <h3 className="flex items-center gap-2 text-sm font-semibold"><Blocks className="size-4" />{t("Xodimlar va Claude muhiti")}</h3>
        <p className="text-xs text-muted-foreground">{t("Kim nimadan foydalanyapti: ochiq sessiyalar, skill, plugin, MCP, rejalashtirilgan vazifalar. Qatorni bosing — to'liq profil.")}</p>
      </div>
      {!q.data ? <Skeleton className="m-4 h-32" /> : (
        <div className="overflow-x-auto"><table className="w-full min-w-[960px] text-sm">
          <thead><tr className="border-b bg-muted/40 text-left text-[11px] uppercase tracking-wide text-muted-foreground">
            {["Xodim", "Qurilmalar", "Akkauntlar", "Ochiq", "Sessiya 7 kun", "Skill", "Plugin", "MCP", "Vazifa", "7 kun"].map((h) => <th key={h} className="px-4 py-2.5 font-medium">{t(h)}</th>)}</tr></thead>
          <tbody>{q.data.map((p) => (
            <tr key={String(p.key)} className="cursor-pointer border-b last:border-0 hover:bg-muted/30" onClick={() => onOpen({ owner: p.key === "none" ? "none" : p.key, title: p.owner?.full_name ?? t("Egasi biriktirilmagan") })}>
              <td className="px-4 py-3">{p.owner ? <><div className="font-medium">{p.owner.full_name}</div><div className="text-xs text-muted-foreground">{p.owner.email}</div></> : <span className="text-muted-foreground">{t("Egasi biriktirilmagan")}</span>}</td>
              <td className="px-4 py-3 text-xs">{p.devices.map((d) => <div key={d.id} className={cn("flex items-center gap-1.5", d.revoked && "text-muted-foreground")}><span className={cn("size-1.5 rounded-full", d.online ? "bg-success" : "bg-muted-foreground/40")} />{d.hostname}{d.revoked && <Badge variant="outline" className="px-1 py-0 text-[9px]">{t("bloklangan")}</Badge>}</div>)}</td>
              <td className="max-w-56 px-4 py-3 text-xs">{p.accounts.map((a) => <div key={a} className="truncate">{a}</div>)}</td>
              <td className="px-4 py-3">{p.live ? <Badge className="bg-success text-success-foreground">{p.live}</Badge> : <span className="text-muted-foreground">0</span>}</td>
              <td className="px-4 py-3 font-mono text-xs">{p.sessions_7d}{!!p.desktop_7d && <div className="text-muted-foreground">+{p.desktop_7d} {t("ilovada")}</div>}</td>
              <td className="px-4 py-3 font-mono text-xs"><span className="inline-flex items-center gap-1"><Sparkles className="size-3" />{p.skills}</span></td>
              <td className="px-4 py-3 font-mono text-xs"><span className="inline-flex items-center gap-1"><Puzzle className="size-3" />{p.plugins}</span></td>
              <td className="px-4 py-3 font-mono text-xs"><span className="inline-flex items-center gap-1"><Server className="size-3" />{p.mcp}</span></td>
              <td className="px-4 py-3 font-mono text-xs">{p.scheduled}</td>
              <td className="px-4 py-3 font-mono text-xs">{M(p.week.new_tokens)}<div className="text-muted-foreground">{USD(p.week.cost_usd)}</div></td>
            </tr>))}</tbody></table>
          {!q.data.length && <p className="p-8 text-center text-sm text-muted-foreground">{t("Hali qurilma ulanmagan")}</p>}</div>)}
    </Card>
  );
}
