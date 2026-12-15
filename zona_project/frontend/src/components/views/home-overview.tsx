"use client";

import { useQuery } from "@tanstack/react-query";
import { endOfMonth, format, startOfMonth, subDays, subMonths } from "date-fns";
import {
  ArrowDownRight, ArrowUpRight, Boxes, Bot, BrainCircuit, CircleHelp, Clock3, Gauge, ListChecks, Minus,
  QrCode, SearchCheck, Timer, TrendingUp, Zap,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { Suspense, useMemo, useState, type ReactNode } from "react";
import {
  Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";

import { axisProps, CHART, tooltipStyle } from "@/components/charts/chart-kit";
import { ErrorState, Page, PageHeader } from "@/components/common/page";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api/client";
import { fmtDay, fmtDT } from "@/lib/format";
import { cn } from "@/lib/utils";

import { AiCard, ApprovalsCard, ConnCard, LevelsCard, PrbcCard, StaffCard, type HomeData } from "./home";

/* ------------------------------------------------------------------ ma'lumot turlari (GET /api/home/?from=&to=) */
interface Summ { total: number; bot: number; bot_pct: number | null; staff: number; open: number; bad: number; l1: number;
  l1_bot: number; l1_pct: number | null; checks: number }
interface Point { t: string; bot: number; staff: number; open: number; bad: number; bot_pct: number | null; l1_pct: number | null;
  ai_req: number; ai_fail: number; ai_tokens: number; ai_usd: number; prbc_opened: number; prbc_done: number; prbc_overdue: number }
interface Change { key: string; sign: "+" | "-" | "~"; cur: number; prev: number; delta: number; unit: string; href: string }
interface AiTot { req: number; fail: number; tokens: number; usd: number; fail_pct: number | null }
interface HomeH extends HomeData {
  generated_at?: string; refreshing?: boolean;
  period: { from: string; to: string; days: number; prev_from: string; prev_to: string; hourly: boolean };
  summary: Summ; prev_summary: Summ;
  business: {
    bot_solved: { value: number; prev: number; pct: number | null; prev_pct: number | null; total: number; drafted?: number; wrong?: number };
    saved: { hours: number | null; prev_hours: number | null; median_s: number | null; median_src: "period" | "30d"; hour_cost: number; sum: number | null };
    speed: { bot_s: number | null; prev_bot_s: number | null; staff_s: number | null; prev_staff_s: number | null; ratio: number | null; median_src: string };
    open: { questions: number; prev: number; open_now: number; oldest_at: string | null; prbc_overdue: number; prbc_oldest_due: string | null };
  };
  series: Point[];
  changes: Change[];
  gaps: { reasons: { reason: string; n: number; pct: number | null }[]; l1_staff: number;
    topics: { key: string; category: string; n: number; example: number; open: number }[];
    trend: { from: string; to: string; total: number; bot_pct: number | null }[]; target: number; to_target: number | null };
  system: {
    support: { total: number; prev_total: number; bot_pct: number | null; prev_bot_pct: number | null };
    prbc: { opened: number; done: number; overdue: number; prev: { opened: number; done: number; overdue: number }; overdue_now: number };
    checks: { n: number; prev: number; prbc: number; onec: number };
    inventory: { n: number | null; prev: number | null };
    ai: AiTot & { prev: AiTot; per_solved_usd: number | null };
  };
  formulas: Record<string, string>;
}

/* ------------------------------------------------------------------ davr: URL (?from&to) va localStorage — refresh'da saqlanadi */
const PRESETS = ["today", "yesterday", "d7", "d30", "month", "lastMonth"] as const;
type Preset = (typeof PRESETS)[number] | "custom";
const LS_KEY = "home-period";
const iso = (d: Date) => format(d, "yyyy-MM-dd");

function presetRange(p: Preset, now = new Date()): [string, string] | null {
  switch (p) {
    case "today": return [iso(now), iso(now)];
    case "yesterday": return [iso(subDays(now, 1)), iso(subDays(now, 1))];
    case "d7": return [iso(subDays(now, 6)), iso(now)];
    case "d30": return [iso(subDays(now, 29)), iso(now)];
    case "month": return [iso(startOfMonth(now)), iso(now)];
    case "lastMonth": { const m = subMonths(now, 1); return [iso(startOfMonth(m)), iso(endOfMonth(m))]; }
    default: return null;
  }
}
const presetOf = (from: string, to: string): Preset =>
  PRESETS.find((p) => { const r = presetRange(p); return r && r[0] === from && r[1] === to; }) ?? "custom";

function readStored(): { preset: Preset; from?: string; to?: string } | null {
  try {
    const v = JSON.parse(localStorage.getItem(LS_KEY) || "null");
    return v && typeof v.preset === "string" ? v : null;
  } catch { return null; }
}

function usePeriod() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const urlFrom = params.get("from");
  const urlTo = params.get("to");
  const [stored] = useState(() => (typeof window === "undefined" ? null : readStored()));
  const [from, to] = useMemo<[string, string]>(() => {
    if (urlFrom && urlTo) return [urlFrom, urlTo];
    if (stored) {
      const r = stored.preset === "custom" ? (stored.from && stored.to ? [stored.from, stored.to] as [string, string] : null) : presetRange(stored.preset);
      if (r) return r;
    }
    return presetRange("today")!;
  }, [urlFrom, urlTo, stored]);
  const set = (f: string, t: string, preset?: Preset) => {
    const p = preset ?? presetOf(f, t);
    try { localStorage.setItem(LS_KEY, JSON.stringify({ preset: p, from: f, to: t })); } catch { /* yashirin rejim */ }
    router.replace(`${pathname}?from=${f}&to=${t}`, { scroll: false });
  };
  return { from, to, preset: presetOf(from, to), set };
}

/* ------------------------------------------------------------------ formatlar */
const nf = (n?: number | null, digits = 0) =>
  n == null ? "—" : n.toLocaleString("ru-RU", { maximumFractionDigits: digits, minimumFractionDigits: 0 });
const dm = fmtDT;
/** Bugungi vaqt — «HH:mm», boshqa kunniki — «dd.MM HH:mm». */
const asOf = (v: string) => { const x = new Date(v); return format(x, iso(x) === iso(new Date()) ? "HH:mm" : "dd.MM HH:mm"); };
const axisLabel = (t: string, hourly: boolean) => (hourly ? t : `${t.slice(8, 10)}.${t.slice(5, 7)}`);

/** ▲ / ▼ farq: yashil — yaxshi tomonga, qizil — yomon; good: "up" | "down" | null (betaraf). */
function Delta({ cur, prev, good, unit = "", pp }: { cur?: number | null; prev?: number | null; good: "up" | "down" | null; unit?: string; pp?: boolean }) {
  const t = useTranslations("home");
  if (cur == null || prev == null) return <span className="text-xs text-muted-foreground">{t("dNone")}</span>;
  const diff = cur - prev;
  if (Math.abs(diff) < 1e-9) return <span className="text-xs text-muted-foreground">{t("dSame")}</span>;
  const better = good == null ? null : good === "up" ? diff > 0 : diff < 0;
  const pct = !pp && prev ? Math.round((100 * diff) / Math.abs(prev)) : null;
  const Icon = diff > 0 ? ArrowUpRight : ArrowDownRight;
  return (
    <span className={cn("inline-flex items-center gap-0.5 text-xs font-medium tabular-nums",
      better == null ? "text-muted-foreground" : better ? "text-success" : "text-destructive")}>
      <Icon className="size-3.5" />
      {diff > 0 ? "+" : "−"}{nf(Math.abs(diff), 1)}{pp ? " p.p." : unit}
      {pct != null && <span className="font-normal opacity-80">({diff > 0 ? "+" : "−"}{Math.abs(pct)}%)</span>}
    </span>
  );
}

/** «?» — formula va manba (bosilganda ochiladi: telefonda ham). */
function Why({ text }: { text?: string }) {
  const t = useTranslations("home");
  if (!text) return null;
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button type="button" aria-label={t("formula")} className="text-muted-foreground hover:text-foreground">
          <CircleHelp className="size-3.5" />
        </button>
      </PopoverTrigger>
      <PopoverContent className="w-72 text-xs leading-relaxed">{text}</PopoverContent>
    </Popover>
  );
}

/* ------------------------------------------------------------------ sahifa */
export function Home() {
  return <Suspense fallback={<Page><Skeleton className="h-96 rounded-xl" /></Page>}><HomeInner /></Suspense>;
}

function HomeInner() {
  const t = useTranslations("home");
  const { from, to, preset, set } = usePeriod();
  const q = useQuery({
    queryKey: ["home", from, to],
    queryFn: async () => (await api.get<HomeH>("home/", { params: { from, to } })).data,
    refetchInterval: (x) => (x.state.data?.refreshing || x.state.data?.questions?.cases_refreshing ? 8_000 : 60_000),
  });
  const d = q.data;
  return (
    <Page>
      <PageHeader title={t("title")} description={t("description")} actions={<PeriodPicker from={from} to={to} preset={preset} set={set} />} />
      {q.isPending ? <Skeleton className="h-96 rounded-xl" /> : !d || !d.business ? <ErrorState title={t("loadError")} onRetry={() => q.refetch()} retryLabel={t("retry")} /> : (
        <div className="space-y-4">
          <p className="text-xs text-muted-foreground">
            {t("periodLine", { from: fmtDay(d.period.from), to: fmtDay(d.period.to), pf: fmtDay(d.period.prev_from), pt: fmtDay(d.period.prev_to) })}
            {d.generated_at && <> <span className="tabular-nums">{t("asOf", { time: asOf(d.generated_at) })}</span></>}
            {d.refreshing && <> · {t("refreshing")}</>}
          </p>
          <Business d={d} />
          <Charts d={d} />
          <div className="grid gap-4 lg:grid-cols-2">
            <Changes d={d} />
            <Gaps d={d} />
          </div>
          <SystemBlocks d={d} />
          <div className="grid gap-4 lg:grid-cols-2">
            <StaffCard d={d} />
            <PrbcCard d={d} />
            <LevelsCard d={d} />
            <ApprovalsCard d={d} />
            <AiCard d={d} />
            <ConnCard d={d} />
          </div>
        </div>
      )}
    </Page>
  );
}

function PeriodPicker({ from, to, preset, set }: { from: string; to: string; preset: Preset; set: (f: string, t: string, p?: Preset) => void }) {
  const t = useTranslations("home");
  const [custom, setCustom] = useState(preset === "custom");
  return (
    <div className="flex flex-wrap items-center justify-end gap-2">
      <div role="radiogroup" aria-label={t("period")} className="flex max-w-full overflow-x-auto rounded-lg border bg-muted/40 p-0.5">
        {[...PRESETS, "custom" as const].map((p) => {
          const on = p === "custom" ? custom || preset === "custom" : !custom && preset === p;
          return (
            <button key={p} type="button" role="radio" aria-checked={on}
              onClick={() => { if (p === "custom") setCustom(true); else { setCustom(false); const r = presetRange(p)!; set(r[0], r[1], p); } }}
              className={cn("shrink-0 rounded-md px-2.5 py-1 text-xs font-medium", on ? "bg-background shadow-xs" : "text-muted-foreground hover:text-foreground")}>
              {t(`p_${p}`)}
            </button>
          );
        })}
      </div>
      {(custom || preset === "custom") && <CustomRange key={`${from}_${to}`} from={from} to={to} set={set} />}
    </div>
  );
}

/** Ixtiyoriy oraliq (dan–gacha): mahalliy qiymatlar davr o'zgarganda key orqali yangilanadi. */
function CustomRange({ from, to, set }: { from: string; to: string; set: (f: string, t: string, p?: Preset) => void }) {
  const t = useTranslations("home");
  const [f, setF] = useState(from);
  const [tt, setT] = useState(to);
  const today = iso(new Date());
  return (
    <form className="flex items-center gap-1.5" onSubmit={(e) => { e.preventDefault(); if (f && tt) set(f <= tt ? f : tt, f <= tt ? tt : f, "custom"); }}>
      <Input type="date" value={f} max={today} onChange={(e) => setF(e.target.value)} className="h-8 w-[140px] text-xs" aria-label={t("from")} />
      <span className="text-xs text-muted-foreground">—</span>
      <Input type="date" value={tt} max={today} onChange={(e) => setT(e.target.value)} className="h-8 w-[140px] text-xs" aria-label={t("to")} />
      <button type="submit" className="h-8 rounded-md bg-primary px-3 text-xs font-medium text-primary-foreground">{t("apply")}</button>
    </form>
  );
}

/* ------------------------------------------------------------------ H2: biznesga foyda — 4 katta karta */
function BigCard({ icon: Icon, label, value, sub, delta, why, tone, href }: {
  icon: typeof Bot; label: string; value: ReactNode; sub?: ReactNode; delta?: ReactNode; why?: string; tone?: "success" | "warning" | "danger"; href?: string;
}) {
  const body = (
    <Card className={cn("h-full gap-1.5 p-4 transition-colors", href && "hover:bg-muted/40")}>
      <div className="flex items-center gap-2 text-xs text-muted-foreground">
        <Icon className="size-4" /><span className="min-w-0 flex-1 truncate">{label}</span>
        <span onClick={(e) => e.preventDefault()}><Why text={why} /></span>
      </div>
      <div className={cn("font-mono text-3xl font-semibold tracking-tight tabular-nums",
        tone === "success" && "text-success", tone === "warning" && "text-warning", tone === "danger" && "text-destructive")}>{value}</div>
      {delta}
      {sub && <div className="text-xs text-muted-foreground">{sub}</div>}
    </Card>
  );
  return href ? <Link href={href} className="block min-w-0">{body}</Link> : <div className="min-w-0">{body}</div>;
}

function Business({ d }: { d: HomeH }) {
  const t = useTranslations("home");
  const b = d.business;
  const f = d.formulas;
  const staffMin = b.speed.staff_s != null ? Math.round(b.speed.staff_s / 60) : null;
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <BigCard icon={Bot} label={t("bSolved")} why={`${f.bot_solved} ${f.independent}`} href="/support/analytics"
        value={nf(b.bot_solved.value)} tone={(b.bot_solved.pct ?? 0) >= d.gaps.target ? "success" : undefined}
        delta={<Delta cur={b.bot_solved.value} prev={b.bot_solved.prev} good="up" />}
        sub={<>{t("bSolvedSub", { pct: b.bot_solved.pct ?? "—", total: nf(b.bot_solved.total) })}
          {d.questions?.cases_total ? <> · {t("bCases", { bot: nf(d.questions.cases_bot ?? 0), total: nf(d.questions.cases_total) })}
            {d.questions.cases_at && <> ({t("asOfShort", { time: asOf(d.questions.cases_at) })}{d.questions.cases_refreshing ? <> · {t("refreshing")}</> : null})</>}</> : null}
          {d.questions?.eval_ind != null && <> · {t("bInd", { all: d.questions.eval_all ?? "—", ind: d.questions.eval_ind })}</>}
          {(b.bot_solved.drafted || b.bot_solved.wrong) ? <> · {t("bNotCounted", { drafted: nf(b.bot_solved.drafted ?? 0), wrong: nf(b.bot_solved.wrong ?? 0) })}</> : null}</>} />
      <BigCard icon={Clock3} label={t("bSaved")} why={f.saved} href="/support/analytics"
        value={b.saved.hours != null ? t("hours", { n: nf(b.saved.hours, 1) }) : "—"}
        delta={<Delta cur={b.saved.hours} prev={b.saved.prev_hours} good="up" unit={` ${t("hUnit")}`} />}
        sub={<>{b.saved.sum != null ? t("bSavedSum", { sum: nf(b.saved.sum) }) : t("bSavedNoCost")}
          {" · "}{t(b.saved.median_src === "30d" ? "bMedian30" : "bMedian", { m: nf(b.saved.median_s != null ? b.saved.median_s / 60 : null, 1) })}</>} />
      <BigCard icon={Zap} label={t("bSpeed")} why={f.speed} href="/support/analytics"
        value={b.speed.ratio != null ? t("times", { n: nf(b.speed.ratio, 1) }) : "—"}
        delta={<Delta cur={b.speed.bot_s} prev={b.speed.prev_bot_s} good="down" unit={` ${t("sUnit")}`} />}
        sub={t("bSpeedSub", { bot: nf(b.speed.bot_s, 1), staff: nf(staffMin) })} />
      <BigCard icon={Timer} label={t("bOpen")} why={f.open} href="/support?status=escalated"
        value={nf(b.open.open_now)} tone={b.open.open_now > 0 || b.open.prbc_overdue > 0 ? "warning" : "success"}
        delta={<span className={cn("text-xs", b.open.prbc_overdue > 0 ? "text-destructive" : "text-muted-foreground")}>
          {t("bOverdue", { n: b.open.prbc_overdue })}</span>}
        sub={t("bOldest", { q: dm(b.open.oldest_at), p: dm(b.open.prbc_oldest_due) })} />
    </div>
  );
}

/* ------------------------------------------------------------------ H3: grafiklar */
function ChartBox({ title, why, sub, children, className }: { title: string; why?: string; sub?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <Card className={cn("min-w-0 gap-2 p-4", className)}>
      <div className="flex items-center gap-2">
        <h3 className="min-w-0 flex-1 truncate text-sm font-semibold">{title}</h3><Why text={why} />
      </div>
      {sub && <div className="text-xs text-muted-foreground">{sub}</div>}
      <div className="h-56 w-full">{children}</div>
    </Card>
  );
}

function Charts({ d }: { d: HomeH }) {
  const t = useTranslations("home");
  const h = d.period.hourly;
  const data = d.series.map((p) => ({ ...p, x: axisLabel(p.t, h), ai_ok: p.ai_req - p.ai_fail }));
  const ai = d.system.ai;
  const x = <XAxis dataKey="x" {...axisProps} interval="preserveStartEnd" minTickGap={12} />;
  const grid = <CartesianGrid stroke={CHART.grid} strokeDasharray="3 3" vertical={false} />;
  const legend = <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 11 }} />;
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <ChartBox title={t("cQuestions")} why={d.formulas.series}
        sub={t("cQuestionsSub", { bot: d.summary.bot, staff: d.summary.staff, open: d.summary.open })}>
        <ResponsiveContainer>
          <BarChart data={data} barCategoryGap="20%">
            {grid}{x}<YAxis {...axisProps} allowDecimals={false} width={28} />
            <Tooltip {...tooltipStyle} />{legend}
            <Bar dataKey="bot" name={t("sBot")} stackId="q" fill={CHART.success} />
            <Bar dataKey="staff" name={t("sStaff")} stackId="q" fill={CHART.primary} />
            <Bar dataKey="open" name={t("sOpen")} stackId="q" fill={CHART.warning} radius={[3, 3, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </ChartBox>
      <ChartBox title={t("cShare")} why={d.formulas.l1} sub={t("cShareSub", { bot: d.summary.bot_pct ?? "—", l1: d.summary.l1_pct ?? "—", target: d.gaps.target })}>
        <ResponsiveContainer>
          <LineChart data={data}>
            {grid}{x}<YAxis {...axisProps} domain={[0, 100]} width={32} unit="%" />
            <Tooltip {...tooltipStyle} formatter={(v) => (v == null ? "—" : `${v}%`)} />{legend}
            <ReferenceLine y={d.gaps.target} stroke={CHART.text} strokeDasharray="4 4" />
            <Line dataKey="bot_pct" name={t("sBotPct")} stroke={CHART.primary} strokeWidth={2} dot={{ r: 3 }} connectNulls />
            <Line dataKey="l1_pct" name={t("sL1Pct")} stroke={CHART.violet} strokeWidth={2} dot={{ r: 3 }} connectNulls />
          </LineChart>
        </ResponsiveContainer>
      </ChartBox>
      <ChartBox title={t("cAi")} why={d.formulas.ai_cost}
        sub={t("cAiSub", { req: nf(ai.req), fail: ai.fail_pct ?? "—", tok: nf(ai.tokens), usd: ai.usd.toFixed(2) })}>
        <ResponsiveContainer>
          <BarChart data={data}>
            {grid}{x}<YAxis {...axisProps} allowDecimals={false} width={40} />
            <Tooltip {...tooltipStyle} />{legend}
            <Bar dataKey="ai_ok" name={t("sAiOk")} stackId="a" fill={CHART.success} />
            <Bar dataKey="ai_fail" name={t("sAiFail")} stackId="a" fill="var(--destructive)" radius={[3, 3, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </ChartBox>
      <ChartBox title={t("cPrbc")} sub={t("cPrbcSub", { o: d.system.prbc.opened, dn: d.system.prbc.done, od: d.system.prbc.overdue, bad: d.summary.bad })}>
        <ResponsiveContainer>
          <BarChart data={data}>
            {grid}{x}<YAxis {...axisProps} allowDecimals={false} width={28} />
            <Tooltip {...tooltipStyle} />{legend}
            <Bar dataKey="prbc_opened" name={t("sOpened")} fill={CHART.primary} />
            <Bar dataKey="prbc_done" name={t("sDone")} fill={CHART.success} />
            <Bar dataKey="prbc_overdue" name={t("sOverdue")} fill="var(--destructive)" />
            <Bar dataKey="bad" name={t("sBad")} fill={CHART.warning} />
          </BarChart>
        </ResponsiveContainer>
      </ChartBox>
    </div>
  );
}

/* ------------------------------------------------------------------ H4: «+» va «−» */
function Changes({ d }: { d: HomeH }) {
  const t = useTranslations("home");
  return (
    <Card className="min-w-0 gap-3 p-4">
      <div className="flex items-center gap-2 font-semibold"><TrendingUp className="size-4" />{t("chTitle")}</div>
      {d.changes.length === 0 ? <p className="text-sm text-muted-foreground">{t("chNone")}</p> : (
        <ul className="grid gap-1.5 text-sm">
          {d.changes.map((c) => {
            const fmt = (v: number) => (c.unit === "pp" ? `${nf(v)}%` : c.unit === "min" ? t("minN", { n: nf(v) }) : c.unit === "s" ? `${nf(v, 1)} s` : c.unit === "h" ? t("hours", { n: nf(v, 1) }) : nf(v));
            const Icon = c.sign === "+" ? ArrowUpRight : c.sign === "-" ? ArrowDownRight : Minus;
            return (
              <li key={c.key}>
                <Link href={c.href || "#"} className="flex min-w-0 items-start gap-2 rounded-md px-1.5 py-1 hover:bg-muted/50">
                  <span className={cn("mt-0.5 grid size-5 shrink-0 place-items-center rounded-full text-[11px] font-bold",
                    c.sign === "+" ? "bg-success/15 text-success" : c.sign === "-" ? "bg-destructive/15 text-destructive" : "bg-muted text-muted-foreground")}>
                    {c.sign === "~" ? <Icon className="size-3" /> : c.sign === "+" ? "+" : "−"}
                  </span>
                  <span className="min-w-0 flex-1">
                    {t(`ch_${c.key}`)}: <b className="tabular-nums">{fmt(c.prev)} → {fmt(c.cur)}</b>
                    {c.unit === "pp" && <span className="text-muted-foreground"> ({c.delta > 0 ? "+" : "−"}{nf(Math.abs(c.delta))} p.p.)</span>}
                  </span>
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}

/* ------------------------------------------------------------------ H5: kamchiliklar va rivojlantirish */
function Gaps({ d }: { d: HomeH }) {
  const t = useTranslations("home");
  const g = d.gaps;
  return (
    <Card className="min-w-0 gap-3 p-4">
      <div className="flex items-center gap-2 font-semibold"><SearchCheck className="size-4" /><span className="flex-1">{t("gTitle")}</span><Why text={d.formulas.reasons} /></div>
      <div className="grid gap-1.5">
        <div className="text-xs text-muted-foreground">{t("gReasons", { n: g.l1_staff })}</div>
        {g.reasons.map((r) => (
          <div key={r.reason} className="grid grid-cols-[120px_1fr_64px] items-center gap-2 text-xs">
            <span className="truncate">{r.reason}</span>
            <span className="h-2 overflow-hidden rounded bg-muted"><span className="block h-full bg-warning" style={{ width: `${r.pct ?? 0}%` }} /></span>
            <span className="text-right tabular-nums">{r.n} · {r.pct ?? 0}%</span>
          </div>
        ))}
      </div>
      <div className="grid gap-1">
        <div className="flex items-center gap-1.5 text-xs text-muted-foreground">{t("gTopics")}<Why text={d.formulas.topics} /></div>
        {g.topics.length === 0 ? <p className="text-sm text-muted-foreground">{t("gNoTopics")}</p> : g.topics.map((x) => (
          <div key={x.key} className="flex min-w-0 items-center gap-2 text-sm">
            <span className="shrink-0 rounded bg-muted px-1.5 text-[11px] tabular-nums">{x.n}</span>
            <Link href={`/support?q=${x.example}`} className="min-w-0 flex-1 truncate hover:underline" title={x.key}>{x.key}</Link>
            <Link href={`/support/knowledge?q=${encodeURIComponent(x.key.slice(0, 40))}`} className="shrink-0 text-xs text-primary hover:underline">{t("gAdd")}</Link>
          </div>
        ))}
      </div>
      <div className="grid gap-1">
        <div className="flex items-center gap-1.5 text-xs text-muted-foreground">{t("gTrend")}<Why text={d.formulas.trend} /></div>
        <div className="grid grid-cols-4 gap-2">
          {g.trend.map((w) => (
            <div key={w.from} className="grid gap-1 text-center">
              <div className="relative h-16 overflow-hidden rounded bg-muted">
                <div className="absolute inset-x-0 bottom-0 bg-primary/70" style={{ height: `${w.bot_pct ?? 0}%` }} />
                <div className="absolute inset-x-0 border-t border-dashed border-foreground/50" style={{ bottom: `${g.target}%` }} />
              </div>
              <span className="text-xs font-medium tabular-nums">{w.bot_pct != null ? `${w.bot_pct}%` : "—"}</span>
              <span className="text-[10px] text-muted-foreground">{w.from.slice(8, 10)}.{w.from.slice(5, 7)}–{w.to.slice(8, 10)}.{w.to.slice(5, 7)}</span>
            </div>
          ))}
        </div>
        {g.to_target != null && <p className="text-xs">{g.to_target > 0 ? t("gToTarget", { n: g.to_target, target: g.target }) : t("gReached", { target: g.target })}</p>}
        <Link href="/support/review" className="text-xs font-medium text-primary hover:underline">{t("gDrafts")}</Link>
      </div>
    </Card>
  );
}

/* ------------------------------------------------------------------ H6: butun tizim bloklari (raqam + Δ) */
function Tile({ icon: Icon, title, href, why, children }: { icon: typeof Bot; title: string; href?: string; why?: string; children: ReactNode }) {
  return (
    <Card className="min-w-0 gap-1.5 p-3.5">
      <div className="flex items-center gap-2 text-xs font-medium text-muted-foreground">
        <Icon className="size-3.5" />
        {href ? <Link href={href} className="min-w-0 flex-1 truncate hover:text-foreground hover:underline">{title}</Link> : <span className="min-w-0 flex-1 truncate">{title}</span>}
        <Why text={why} />
      </div>
      {children}
    </Card>
  );
}

function Num({ v, children }: { v: ReactNode; children?: ReactNode }) {
  return <div className="flex flex-wrap items-baseline gap-x-2"><span className="font-mono text-xl font-semibold tabular-nums">{v}</span>{children}</div>;
}

function SystemBlocks({ d }: { d: HomeH }) {
  const t = useTranslations("home");
  const s = d.system;
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
      <Tile icon={Bot} title={t("tSupport")} href="/support">
        <Num v={nf(s.support.total)}><Delta cur={s.support.total} prev={s.support.prev_total} good={null} /></Num>
        <div className="text-xs text-muted-foreground">{t("tBotPct", { n: s.support.bot_pct ?? "—" })} <Delta cur={s.support.bot_pct} prev={s.support.prev_bot_pct} good="up" pp /></div>
      </Tile>
      <Tile icon={ListChecks} title={t("tPrbc")} href="/prbc/tasks">
        <Num v={nf(s.prbc.done)}><Delta cur={s.prbc.done} prev={s.prbc.prev.done} good="up" /></Num>
        <div className="text-xs text-muted-foreground">{t("tPrbcSub", { o: s.prbc.opened, od: s.prbc.overdue, now: s.prbc.overdue_now })}</div>
      </Tile>
      <Tile icon={Gauge} title={t("tChecks")} href="/support" why={d.formulas.checks}>
        <Num v={nf(s.checks.n)}><Delta cur={s.checks.n} prev={s.checks.prev} good="up" /></Num>
        <div className="text-xs text-muted-foreground">PRBC {s.checks.prbc} · 1C {s.checks.onec}</div>
      </Tile>
      <Tile icon={Boxes} title={t("tInv")} href="/inv/history" why={d.formulas.inventory}>
        <Num v={nf(s.inventory.n)}><Delta cur={s.inventory.n} prev={s.inventory.prev} good={null} /></Num>
        <div className="text-xs text-muted-foreground">{t("tInvSub")}</div>
      </Tile>
      <Tile icon={QrCode} title="QR Drive" href="/qr">
        <Num v="—" />
        <div className="text-xs text-muted-foreground">{t("tQrSub")}</div>
      </Tile>
      <Tile icon={BrainCircuit} title={t("tAi")} href="/ai-history" why={d.formulas.ai_cost}>
        <Num v={`$${s.ai.usd.toFixed(2)}`}><Delta cur={s.ai.fail_pct} prev={s.ai.prev.fail_pct} good="down" pp /></Num>
        <div className="text-xs text-muted-foreground">{t("tAiSub", { req: nf(s.ai.req), fail: s.ai.fail_pct ?? "—",
          per: s.ai.per_solved_usd != null ? `$${s.ai.per_solved_usd.toFixed(3)}` : "—" })}</div>
      </Tile>
    </div>
  );
}
