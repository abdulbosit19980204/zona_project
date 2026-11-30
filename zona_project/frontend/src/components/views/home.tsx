"use client";

import { Bot, BrainCircuit, CheckCheck, Gauge, ListChecks, PlugZap, Signal, Users } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { type ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { cn } from "@/lib/utils";

/** Haqiqiy AI limitlari (zona.ai.budget.report): bugun / oy sarfi, limitlar, foizlar */
type AiBudget = {
  name: string; blocked: string; reset_at: string; pct: Partial<Record<"daily_requests" | "daily_tokens" | "monthly_usd", number>>;
  limits: { daily_requests?: number; daily_tokens?: number; monthly_usd?: number; models?: Record<string, { rpd?: number; rpd_seen?: number }> };
  today: { requests: number; tokens: number; usd: number }; month: { requests: number; tokens: number; usd: number };
  per_model: Record<string, number>; monthly_token_budget?: number; monthly_request_budget?: number;
};

export interface HomeData {
  days: number;
  questions: { total: number; bot: number; bot_pct: number | null; prev_total: number; prev_bot_pct: number | null;
    escalated: number; open: number; eval_all: number | null; eval_ind: number | null; cases_total?: number | null; cases_bot?: number | null;
    cases_at?: string | null; cases_refreshing?: boolean } | null;
  levels: { l1: number; l2: number; l1_bot: number; l1_bot_pct: number | null; target: number; l1_staff: number;
    reasons: Record<string, number>; items: { id: number; text: string; reason: string; group: string }[] } | null;
  staff: { rows: { id: number; name: string; answers: number; handoffs: number; clarifications: number; messages: number;
    median_s: number | null }[] } | null;
  prbc: { open: number; overdue: number; due_soon: number; done_today: number; done_week: number; on_time_pct: number | null;
    median_minutes: number | null; untasked: number; by_assignee: { name: string; open: number; overdue: number }[] } | null;
  approvals: { counts: Record<string, number>; pending: { id: number; question: number; actions: string[]; expires_at: string }[] } | null;
  ai: { providers: { name: string; state: string; ok: number; fail: number; error: string }[]; daily_used: number;
    daily_limit: number; daily_pct: number; budgets?: AiBudget[] } | null;
  connections: {
    bots: { name: string; enabled: boolean; mode: string; last_ok_at: string | null; last_error: string }[];
    prbc: { ready: boolean; enabled: boolean; last_sync_at: string | null; error: string } | null;
    onec: { code: string; name: string; enabled: boolean; ok: boolean | null; checked_at: string | null; error: string }[];
  } | null;
}

export type HT = ReturnType<typeof useTranslations<"home">>;
/** «5 daq oldin» / «3 soatdan keyin» — interfeys tilida. */
export function rel(t: HT, v?: string | null) {
  if (!v) return "—";
  const diff = (new Date(v).getTime() - Date.now()) / 60_000;
  const m = Math.abs(diff);
  const [n, unit] = m < 60 ? [Math.max(1, Math.round(m)), "m"] : m < 48 * 60 ? [Math.round(m / 60), "h"] : [Math.round(m / 1440), "d"];
  return t(diff < 0 ? `ago_${unit}` : `in_${unit}`, { n });
}
/** Javob vaqti: < 90 s — soniya, aks holda daqiqa (birliklar interfeys tilida — U5). */
export const mins = (t: HT, s?: number | null) => (s == null ? "—" : s < 90 ? t("secN", { n: Math.round(s) }) : t("minN", { n: Math.round(s / 60) }));

export function Section({ icon: Icon, title, href, linkLabel, children }: {
  icon: typeof Bot; title: string; href?: string; linkLabel?: string; children: ReactNode;
}) {
  return (
    <Card className="min-w-0 gap-3 p-4">
      <div className="flex items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2 font-semibold"><Icon className="size-4 shrink-0" /><span className="truncate">{title}</span></div>
        {href && <Link href={href} className="shrink-0 text-xs font-medium text-primary hover:underline">{linkLabel}</Link>}
      </div>
      {children}
    </Card>
  );
}

export function Empty({ text }: { text: string }) {
  return <p className="text-sm text-muted-foreground">{text}</p>;
}

export function PrbcCard({ d }: { d: HomeData }) {
  const t = useTranslations("home");
  const p = d.prbc;
  return (
    <Section icon={ListChecks} title={t("prbcTitle")} href="/prbc" linkLabel={t("open")}>
      {!p ? <Empty text={t("na")} /> : (
        <>
          <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
            <span>{t("pOpen")}: <b className="tabular-nums">{p.open}</b></span>
            <span className={cn(p.overdue > 0 && "text-destructive")}>{t("pOverdue")}: <b className="tabular-nums">{p.overdue}</b></span>
            <span>{t("pToday")}: <b className="tabular-nums">{p.done_today}</b></span>
            {p.on_time_pct != null && <span>{t("pOnTime")}: <b className="tabular-nums">{p.on_time_pct}%</b></span>}
            {p.untasked > 0 && <span className="text-warning">{t("pUntasked")}: <b className="tabular-nums">{p.untasked}</b></span>}
          </div>
          {p.by_assignee.length === 0 ? <Empty text={t("pNone")} /> : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead><tr className="text-left text-xs text-muted-foreground">
                  <th className="py-1 font-medium">{t("person")}</th><th className="py-1 text-right font-medium">{t("pOpen")}</th>
                  <th className="py-1 text-right font-medium">{t("pOverdue")}</th>
                </tr></thead>
                <tbody>
                  {p.by_assignee.map((r) => (
                    <tr key={r.name} className="border-t">
                      <td className="max-w-0 truncate py-1.5 pr-2">{r.name}</td>
                      <td className="py-1.5 text-right tabular-nums">{r.open}</td>
                      <td className={cn("py-1.5 text-right tabular-nums", r.overdue > 0 && "font-semibold text-destructive")}>{r.overdue}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </Section>
  );
}

export function StaffCard({ d }: { d: HomeData }) {
  const t = useTranslations("home");
  const rows = d.staff?.rows ?? [];
  return (
    <Section icon={Users} title={t("staffTitle")} href="/support/analytics" linkLabel={t("open")}>
      {rows.length === 0 ? <Empty text={t("staffNone")} /> : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="text-left text-xs text-muted-foreground">
              <th className="py-1 font-medium">{t("person")}</th><th className="py-1 text-right font-medium">{t("sAnswers")}</th>
              <th className="py-1 text-right font-medium">{t("sHandoffs")}</th><th className="py-1 text-right font-medium">{t("sSpeed")}</th>
            </tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} className="border-t">
                  <td className="max-w-0 truncate py-1.5 pr-2">{r.name}</td>
                  <td className="py-1.5 text-right tabular-nums">{r.answers}</td>
                  <td className="py-1.5 text-right tabular-nums">{r.handoffs}</td>
                  <td className="py-1.5 text-right tabular-nums">{mins(t, r.median_s)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Section>
  );
}

export function LevelsCard({ d }: { d: HomeData }) {
  const t = useTranslations("home");
  const lv = d.levels;
  return (
    <Section icon={Gauge} title={t("l1Title")} href="/support" linkLabel={t("open")}>
      {!lv || lv.l1 === 0 ? <Empty text={t("na")} /> : (
        <>
          <div className="flex flex-wrap gap-1.5">
            {Object.entries(lv.reasons).filter(([, n]) => n > 0).map(([r, n]) => (
              <Badge key={r} variant="outline" className="font-normal">{r} · {n}</Badge>
            ))}
          </div>
          <ul className="grid gap-1 text-sm">
            {lv.items.map((it) => (
              <li key={it.id} className="flex min-w-0 gap-2">
                <span className="shrink-0 rounded bg-muted px-1.5 text-[11px] text-muted-foreground">{it.reason}</span>
                <Link href={`/support?q=${it.id}`} className="min-w-0 flex-1 truncate hover:underline" title={it.text}>{it.text}</Link>
              </li>
            ))}
          </ul>
        </>
      )}
    </Section>
  );
}

export function ApprovalsCard({ d }: { d: HomeData }) {
  const t = useTranslations("home");
  const a = d.approvals;
  const keys = ["pending", "done", "rejected", "expired", "failed"];
  return (
    <Section icon={CheckCheck} title={t("aprTitle")} href="/settings?s=actions" linkLabel={t("open")}>
      {!a ? <Empty text={t("na")} /> : (
        <>
          <div className="flex flex-wrap gap-1.5">
            {keys.map((k) => (
              <Badge key={k} variant="outline" className={cn("font-normal", k === "pending" && (a.counts[k] ?? 0) > 0 && "border-warning/50 text-warning")}>
                {t(`apr_${k}`)} · {a.counts[k] ?? 0}
              </Badge>
            ))}
          </div>
          {a.pending.length === 0 ? <Empty text={t("aprNone")} /> : (
            <ul className="grid gap-1 text-sm">
              {a.pending.map((r) => (
                <li key={r.id} className="flex min-w-0 justify-between gap-2">
                  <Link href={`/support?q=${r.question}`} className="min-w-0 truncate hover:underline">{r.actions.join(", ")}</Link>
                  <span className="shrink-0 text-xs text-muted-foreground">{t("aprUntil", { when: rel(t, r.expires_at) })}</span>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </Section>
  );
}

export function AiCard({ d }: { d: HomeData }) {
  const t = useTranslations("home");
  const a = d.ai;
  const tone = (s: string) => (s === "ok" ? "border-success/40 text-success" : s === "idle" ? "text-muted-foreground" : "border-destructive/40 text-destructive");
  return (
    <Section icon={BrainCircuit} title={t("aiTitle")} href="/settings?s=ai" linkLabel={t("open")}>
      {!a ? <Empty text={t("na")} /> : (
        <>
          {a.providers.length === 0 ? <Empty text={t("aiNone")} /> : (
            <ul className="grid gap-1.5 text-sm">
              {a.providers.map((p) => (
                <li key={p.name} className="flex min-w-0 items-center gap-2">
                  <Badge variant="outline" className={cn("font-normal", tone(p.state))}>{t.has(`ai_${p.state}`) ? t(`ai_${p.state}`) : p.state}</Badge>
                  <span className="min-w-0 flex-1 truncate">{p.name}</span>
                  <span className="shrink-0 text-xs tabular-nums text-muted-foreground">✅ {p.ok} · ❌ {p.fail}</span>
                </li>
              ))}
            </ul>
          )}
          {(a.budgets ?? []).map((b) => <BudgetRow key={b.name} b={b} />)}
          {a.daily_limit > 0 && <p className="text-xs text-muted-foreground">{t("aiLimit", { used: a.daily_used, limit: a.daily_limit, pct: a.daily_pct })}</p>}
        </>
      )}
    </Section>
  );
}

export function ConnCard({ d }: { d: HomeData }) {
  const t = useTranslations("home");
  const c = d.connections;
  const dot = (ok: boolean | null) => <Signal className={cn("size-3.5 shrink-0", ok ? "text-success" : ok === false ? "text-destructive" : "text-muted-foreground")} />;
  return (
    <Section icon={PlugZap} title={t("connTitle")} href="/settings?s=prbc" linkLabel={t("open")}>
      {!c ? <Empty text={t("na")} /> : (
        <ul className="grid gap-1.5 text-sm">
          {c.bots.map((b) => (
            <li key={b.name} className="flex min-w-0 items-center gap-2" title={b.last_error || undefined}>
              {dot(b.enabled && !b.last_error)}<span className="min-w-0 flex-1 truncate">{t("cBot")}: {b.name}</span>
              <span className="shrink-0 text-xs text-muted-foreground">{rel(t, b.last_ok_at)}</span>
            </li>
          ))}
          {c.prbc && (
            <li className="flex min-w-0 items-center gap-2" title={c.prbc.error || undefined}>
              {dot(c.prbc.ready && !c.prbc.error)}<span className="min-w-0 flex-1 truncate">PRBC</span>
              <span className="shrink-0 text-xs text-muted-foreground">{c.prbc.ready ? t("cSync", { when: rel(t, c.prbc.last_sync_at) }) : t("cOff")}</span>
            </li>
          )}
          {c.onec.map((o) => (
            <li key={o.code} className="flex min-w-0 items-center gap-2" title={o.error || undefined}>
              {dot(o.enabled ? o.ok : null)}<span className="min-w-0 flex-1 truncate">1C: {o.name || o.code}</span>
              <span className="shrink-0 text-xs text-muted-foreground">{o.enabled ? t("cChecked", { when: rel(t, o.checked_at) }) : t("cOff")}</span>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

export const fmtN = (n?: number) => (n ?? 0).toLocaleString("ru-RU");

/** Bitta provayderning haqiqiy limitlari: bugun (so'rov / token) va oy ($ byudjet) — progress chiziqlari bilan. */
function BudgetRow({ b }: { b: AiBudget }) {
  const t = useTranslations("home");
  const bar = (pct: number) => (
    <span className="h-1.5 w-full overflow-hidden rounded bg-muted">
      <span className={cn("block h-full", pct >= 95 ? "bg-destructive" : pct >= 80 ? "bg-warning" : "bg-success")}
        style={{ width: `${Math.min(100, pct)}%` }} />
    </span>
  );
  if (b.blocked) return <p className="text-xs text-muted-foreground">⛔ {b.name}: {b.blocked}</p>;
  const L = b.limits;
  // o'lchangan (429 dan o'rganilgan) model sig'imlari — limit yozilmagan yangi kalitda ham
  const seen = Object.entries(L.models ?? {}).filter(([, v]) => v.rpd != null || v.rpd_seen != null)
    .map(([m, v]) => `${m} ${b.per_model[m] ?? 0}/${v.rpd ?? v.rpd_seen}${v.rpd == null ? "*" : ""}`);
  return (
    <div className="grid gap-1 rounded-lg border p-2 text-xs">
      <span className="font-medium">{b.name}</span>
      <span className="text-muted-foreground">{t("aiUsage", { req: b.today.requests, tok: fmtN(b.today.tokens), mtok: fmtN(b.month.tokens) })}</span>
      {seen.length > 0 && <span className="text-muted-foreground">{t("aiModels", { list: seen.join(", ") })}</span>}
      {L.daily_requests != null && (
        <span className="grid gap-0.5">
          <span className="text-muted-foreground">{t("aiDayReq", { used: b.today.requests, limit: L.daily_requests, pct: b.pct.daily_requests ?? 0 })}</span>
          {bar(b.pct.daily_requests ?? 0)}
        </span>
      )}
      {L.daily_tokens != null && (
        <span className="grid gap-0.5">
          <span className="text-muted-foreground">{t("aiDayTok", { used: fmtN(b.today.tokens), limit: fmtN(L.daily_tokens), pct: b.pct.daily_tokens ?? 0 })}</span>
          {bar(b.pct.daily_tokens ?? 0)}
        </span>
      )}
      {L.monthly_usd != null && (
        <span className="grid gap-0.5">
          <span className="text-muted-foreground">{t("aiMonthUsd", { used: b.month.usd.toFixed(2), limit: L.monthly_usd, pct: b.pct.monthly_usd ?? 0,
            tok: fmtN(b.monthly_token_budget), req: fmtN(b.monthly_request_budget) })}</span>
          {bar(b.pct.monthly_usd ?? 0)}
        </span>
      )}
    </div>
  );
}
