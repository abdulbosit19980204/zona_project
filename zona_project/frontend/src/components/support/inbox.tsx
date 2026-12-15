"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, Bot, BookOpen, CheckCheck, CircleCheck, CircleX, ExternalLink, Hourglass, Image as ImageIcon, Inbox, Loader2, MessageSquareReply, Search, Send, SlidersHorizontal, Sparkles, Tag as TagIcon, ThumbsDown, ThumbsUp, UserRound, Users, X } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useMemo, useState, type ReactNode } from "react";

import { EmptyState } from "@/components/common/page";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { useCan } from "@/hooks/use-org";
import { fmtNum } from "@/lib/format";
import { cn } from "@/lib/utils";

import { supportApi, SYS_APPS, SYS_CATEGORIES, SYS_ORIGINS, type MsgStatus, type Resolution, type SupportMessage, type SupportStats } from "./api";
import { fmtDate, Initials, MsgBadge, stageLabel, useSupportMutation, useSupportStats } from "./common";
import { dimLabel } from "./explore";
import { useSt, type SKey, type ST } from "./i18n";
import { MediaRow } from "./media";
import { SupportShell } from "./shell";
import { smartFilter } from "./smart-search";

type Filter = "open" | MsgStatus | "all";
type ResFilter = "any" | "open" | "yes" | "no" | "asked";

/** Savol yakuni belgisi: hal bo'ldi / hal bo'lmadi / tasdiq kutilmoqda (noma'lum bo'lsa — hech narsa). */
function ResolutionMark({ r, t, label = false }: { r: Resolution; t: ST; label?: boolean }) {
  if (!r) return label ? <span className="text-muted-foreground">{t("r_")}</span> : null;
  const Icon = r === "yes" ? CircleCheck : r === "no" ? CircleX : r === "work" ? Loader2 : Hourglass;
  const tone = r === "yes" ? "text-success" : r === "no" ? "text-destructive" : "text-warning";
  return (
    <span className={cn("inline-flex items-center gap-1", tone)} title={t(`r_${r}` as SKey)}>
      <Icon className="size-3.5 shrink-0" />{label && <span>{t(`r_${r}` as SKey)}</span>}
    </span>
  );
}
const STATUS_DOT: Record<MsgStatus, string> = {
  new: "bg-primary", escalated: "bg-warning", drafted: "bg-violet-500", answered: "bg-success", closed: "bg-muted-foreground/40",
  ignored: "bg-muted-foreground/40",
};

/** Guruh savollari: chapda ro'yxat, o'rtada suhbat va javob yozish, keng ekranda o'ngda tafsilotlar. */
const DRILL_LABEL: Record<string, SKey> = {
  total: "anQuestions", yes: "r_yes", no: "r_no", work: "r_work", asked: "r_asked", unknown: "r_", bot: "kpiBot",
  staff: "kpiStaff", unanswered: "anUnanswered", open: "anOpenNow",
};

const BOT_TARGET = 80;  // egasining maqsadi: L1 savollarning ≥80% ini bot o'zi yopadi
const PAGE = 100;       // savollar ro'yxati bir martada shuncha yuklanadi

/** Bosh sahifa holat paneli: bot hal qilgan ulush (maqsad 80%, o'tgan haftaga nisbatan), kimga uzatilgan,
 *  xato javoblar va tasdiq navbati — har biri o'z sahifasiga havola. */
function StatusPanel({ t, total, bot, panel, escalated, queue, onEscalated }: {
  t: ST; total?: number; bot: number; panel?: SupportStats["panel"]; escalated: number; queue: number; onEscalated: () => void;
}) {
  const pct = total ? Math.round((100 * bot) / total) : 0;
  const prevPct = panel?.prev_total ? Math.round((100 * panel.prev_bot) / panel.prev_total) : null;
  const delta = prevPct == null ? null : pct - prevPct;
  const card = "flex min-w-0 flex-col gap-1 rounded-xl border bg-card px-3 py-2 shadow-xs";
  return (
    <div className="mb-3 grid shrink-0 grid-cols-2 gap-2 lg:grid-cols-4">
      <div className={card}>
        <span className="flex items-center gap-1.5 text-xs text-muted-foreground"><Bot className="size-3.5 text-success" />{t("kpiBotShare")}</span>
        <span className="flex items-baseline gap-2">
          <b className={cn("text-2xl tabular-nums", pct >= BOT_TARGET ? "text-success" : "text-foreground")}>{total ? `${pct}%` : "—"}</b>
          {delta != null && delta !== 0 && (
            <span className={cn("text-xs tabular-nums", delta > 0 ? "text-success" : "text-destructive")}>
              {delta > 0 ? "▲" : "▼"} {Math.abs(delta)} {t("kpiPp")}
            </span>
          )}
        </span>
        <div className="relative h-1.5 overflow-hidden rounded-full bg-muted" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}
          aria-label={t("kpiBotShare")}>
          <div className="h-full rounded-full bg-success" style={{ width: `${Math.min(100, pct)}%` }} />
          <div className="absolute inset-y-0 w-0.5 bg-foreground/60" style={{ left: `${BOT_TARGET}%` }} title={t("kpiTarget", { n: BOT_TARGET })} />
        </div>
        <span className="text-[11px] text-muted-foreground">{t("kpiBotOf", { bot, total: total ?? 0, n: BOT_TARGET })}</span>
        {panel?.cases && panel.cases.total > 0 && (
          <span className="truncate text-[11px] text-muted-foreground" title={t("kpiCasesHint")}>
            {t("kpiCases", { bot: panel.cases.bot, total: panel.cases.total, pct: Math.round((100 * panel.cases.bot) / panel.cases.total) })}
          </span>
        )}
        {panel?.eval && (
          <span className="truncate text-[11px] text-muted-foreground" title={t("kpiEvalHint")}>
            {t("kpiEval", { all: panel.eval.coverage_pct, ind: panel.eval.independent?.coverage_pct ?? "—" })}
          </span>
        )}
      </div>
      <button type="button" onClick={onEscalated} className={cn(card, "text-left hover:border-primary/40")}>
        <span className="flex items-center gap-1.5 text-xs text-muted-foreground"><UserRound className="size-3.5 text-warning" />{t("kpiHuman")}</span>
        <b className="text-2xl tabular-nums">{escalated}</b>
        <span className="truncate text-[11px] text-muted-foreground">
          {(panel?.escalated_by_owner ?? []).slice(0, 3).map((o) => `${o.name} ${o.count}`).join(" · ") || "—"}
        </span>
      </button>
      <Link href="/support/review?view=answers" className={cn(card, "hover:border-primary/40")}>
        <span className="flex items-center gap-1.5 text-xs text-muted-foreground"><ThumbsDown className="size-3.5 text-destructive" />{t("kpiWrong")}</span>
        <b className={cn("text-2xl tabular-nums", (panel?.wrong ?? 0) > 0 && "text-destructive")}>{panel?.wrong ?? 0}</b>
        <span className="text-[11px] text-muted-foreground">{t("kpiWrongHint")}{panel?.liked ? ` · ${t("kpiLiked", { n: panel.liked })}` : ""}{panel?.misroute ? ` · ${t("kpiMisroute", { n: panel.misroute })}` : ""}</span>
      </Link>
      <Link href="/support/review" className={cn(card, "hover:border-primary/40")}>
        <span className="flex items-center gap-1.5 text-xs text-muted-foreground"><CheckCheck className="size-3.5" />{t("kpiQueue")}</span>
        <b className="text-2xl tabular-nums">{queue}</b>
        <span className="text-[11px] text-muted-foreground">{t("kpiQueueHint")}</span>
      </Link>
    </div>
  );
}

/** L1 o'lchovi (7 kun): L1 — ma'lumot yoki tekshiruv bilan yopiladigan savol; maqsad — ≥90% i xodimsiz. Xodimga ketgan
 *  L1 — sababi bilan (standart yo'q / tekshiruv yo'q / kontekst / AI yo'q), har biri savolga havola. */
function L1Strip({ t, lv }: { t: ST; lv: NonNullable<NonNullable<SupportStats["panel"]>["levels"]> }) {
  const pct = lv.l1_bot_pct ?? 0;
  const reasons = Object.entries(lv.reasons).filter(([, n]) => n > 0).map(([r, n]) => `${r} ${n}`).join(" · ");
  return (
    <details className="mb-3 shrink-0 rounded-xl border bg-card px-3 py-2 text-xs shadow-xs">
      <summary className="flex cursor-pointer flex-wrap items-baseline gap-x-2 gap-y-0.5">
        <b className="text-sm">{t("l1Title")}</b>
        <span className={cn("tabular-nums font-semibold", pct >= lv.target ? "text-success" : "text-foreground")}>
          {t("l1Bot", { pct, bot: lv.l1_bot, total: lv.l1 })}
        </span>
        <span className="text-muted-foreground">{t("l1Target", { n: lv.target })} · {t("l1Staff", { n: lv.l1_staff })}{reasons ? ` — ${reasons}` : ""} · L2 {lv.l2}{lv.not_q ? ` · ${t("l1NotQ", { n: lv.not_q })}` : ""}</span>
      </summary>
      <p className="mt-1.5 text-[11px] text-muted-foreground">{t("l1Hint")}</p>
      {lv.items.length > 0 && (
        <ul className="mt-1.5 grid gap-1">
          {lv.items.map((it) => (
            <li key={it.id} className="flex min-w-0 gap-2">
              <span className="shrink-0 rounded bg-muted px-1.5 text-[11px] text-muted-foreground">{it.reason}</span>
              <Link href={`/support?q=${it.id}`} className="min-w-0 flex-1 truncate hover:underline" title={it.text}>{it.text}</Link>
              <span className="hidden shrink-0 text-muted-foreground sm:inline">{it.group}</span>
            </li>
          ))}
        </ul>
      )}
    </details>
  );
}

export function SupportInbox() {
  return <Suspense><InboxInner /></Suspense>;
}

/** Tahlildan o'tilgan bo'lsa (?drill=...&days=30) — aynan tahlil sanagan savollar ro'yxati. */
function useDrill() {
  const p = useSearchParams();
  const drill = p.get("drill");
  if (p.get("q")) return { id: p.get("q")!, drill: "total" };  // admin chatidan: aynan bitta savol
  if (p.get("ex")) {  // konstruktor / agent tafsilotidan: aynan o'sha filtrlar
    const params: Record<string, string> = { ex: "1", drill: "total" };
    p.forEach((v, k) => { if (v && (k.startsWith("f_") || ["days", "from", "to", "scope"].includes(k))) params[k] = v; });
    return params;
  }
  if (!drill || !DRILL_LABEL[drill]) return null;
  const params: Record<string, string> = { drill };
  for (const k of ["days", "from", "to"]) { const v = p.get(k); if (v) params[k] = v; }
  return params;
}

function InboxInner() {
  const t = useSt();
  const drill = useDrill();
  const sp = useSearchParams();
  const [filter, setFilter] = useState<Filter>("open");
  const [res, setRes] = useState<ResFilter>("any");
  const [q, setQ] = useState("");
  const [selected, setSelected] = useState<number | null>(() => Number(sp.get("q")) || null);
  const [adv, setAdv] = useState<Record<string, string>>({});
  const [showAdv, setShowAdv] = useState(false);
  const [sel, setSel] = useState<Set<number>>(new Set());
  const status = filter === "open" ? "escalated,drafted,new" : filter;
  // «Javob kutmoqda» / «Xodim kutmoqda» / «Qoralama» — paneldagi son bilan bir xil doira (7 kun, testsiz, «hal bo'ldi» siz; AN8)
  const waiting = filter === "open" || filter === "escalated" || filter === "drafted";
  const advCount = Object.entries(adv).filter(([k, v]) => v && k !== "scope").length;
  const exParams = useMemo(() => {
    if (!advCount) return null;
    const p: Record<string, string> = { ex: "1", scope: adv.scope || "all", limit: "500" };
    if (adv.from || adv.to) { p.from = adv.from || adv.to; p.to = adv.to || adv.from; } else p.days = "3650";
    Object.entries(adv).forEach(([k, v]) => { if (v && k.startsWith("f_")) p[k] = v; });
    if (filter !== "all") p.f_status = status;
    if (res !== "any") p.f_resolution = res === "open" ? "noma'lum,asked,work" : res;
    return p;
  }, [adv, advCount, filter, res, status]);
  const tagsQ = useQuery({ queryKey: ["support", "tags"], queryFn: supportApi.tags, staleTime: 5 * 60_000 });
  const tagTitle = useMemo(() => Object.fromEntries((tagsQ.data ?? []).map((x) => [x.key, x.title])), [tagsQ.data]);
  const stats = useSupportStats();  // SupportShell yangilaydi
  // Ro'yxat 100 tadan yuklanadi (har 15 s yangilanadi — 300 ta ~0,9 s va ~650 KB edi); «Yana yuklash» +100.
  // Filtr o'zgarsa yana 100 dan boshlanadi.
  const pageKey = `${status}|${res}`;
  const [more, setMore] = useState({ key: pageKey, n: PAGE });
  const limit = more.key === pageKey ? more.n : PAGE;
  const list = useQuery({
    queryKey: ["support", "messages", status, res, drill, exParams, limit],
    queryFn: () => supportApi.messages(drill ? { ...drill, limit: 500 } : exParams
      ?? { status, limit, ...(waiting ? { waiting: 1, days: 7 } : {}), ...(res === "any" ? {} : { resolution: res }) }),
    refetchInterval: 15_000,
    placeholderData: keepPreviousData,
  });
  const canMore = !drill && !exParams && (list.data?.length ?? 0) >= limit;
  const shown = useMemo(() => (list.data ? smartFilter(list.data, q,
    (m) => `${m.user_name} ${m.user_username} ${m.group_title} ${m.problem} ${m.text} ${m.ocr_text} ${m.entry_title}`) : undefined), [list.data, q]);
  const s = stats.data;
  const bs = s?.by_status ?? {};
  const ws = s?.waiting ?? bs;
  const botClosed = ["template", "faq", "rule", "ai", "image", "prbc"].reduce((n, k) => n + (s?.by_stage[k] ?? 0), 0);
  const inList = useMemo(() => shown?.find((m) => m.id === selected) ?? null, [shown, selected]);
  // havola (?q=) bilan ochilgan savol ro'yxatda bo'lmasa (eskiroq yoki boshqa holatda) — alohida yuklanadi
  const one = useQuery({
    queryKey: ["support", "message", selected],
    queryFn: () => supportApi.message(selected as number),
    enabled: !!selected && !!list.data && !inList,
  });
  const current = inList ?? (one.data && one.data.id === selected ? one.data : null);
  const queue = (s?.entries.new ?? 0) + (s?.entries.review ?? 0) + (s?.pending_edits ?? 0);
  const can = useCan();
  const bulk = useSupportMutation((v: { ids: number[]; value: "yes" | "no" }) => supportApi.resolveBulk(v.ids, v.value),
    (r) => t("resBulkDone", { n: r.done }));
  const toggleSel = (id: number) => setSel((x) => { const n = new Set(x); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  const allShown = !!shown?.length && shown.every((m) => sel.has(m.id));

  return (
    <SupportShell title={t("inboxTitle")} description={t("inboxDesc2")} fill>
      <StatusPanel t={t} total={s?.total} bot={s?.panel?.bot ?? botClosed} panel={s?.panel} escalated={bs.escalated ?? 0} queue={queue}
        onEscalated={() => setFilter("escalated")} />
      {s?.panel?.levels && s.panel.levels.l1 > 0 && <L1Strip t={t} lv={s.panel.levels} />}

      <div className="grid min-h-[560px] flex-1 overflow-hidden rounded-xl border bg-card shadow-xs lg:grid-cols-[minmax(300px,360px)_1fr] 2xl:grid-cols-[360px_1fr_300px]">
        {/* ro'yxat */}
        <div className={cn("flex min-h-0 flex-col border-r", current && "hidden lg:flex")}>
          <div className="grid gap-2.5 border-b p-3">
            <div className="relative">
              <Search className="absolute left-2.5 top-2.5 size-4 text-muted-foreground" />
              <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("search")} className="h-9 bg-muted/40 pl-8" />
            </div>
            {drill && (
              <div className="flex items-center gap-2 rounded-lg border border-primary/30 bg-primary/5 px-2.5 py-1.5 text-xs">
                <span className="min-w-0 flex-1">
                  <span className="text-muted-foreground">{t("drillFrom")}: </span>
                  <b>{t(DRILL_LABEL[drill.drill])}</b>
                  <span className="text-muted-foreground"> · {drill.from ? `${drill.from} — ${drill.to ?? drill.from}` : t("drillDays", { n: drill.days ?? 30 })}
                    {list.data ? ` · ${list.data.length}` : ""}</span>
                </span>
                <Link href="/support" className="rounded p-0.5 text-muted-foreground hover:bg-muted hover:text-foreground" aria-label={t("drillClear")} title={t("drillClear")}>
                  <X className="size-3.5" />
                </Link>
              </div>
            )}
            {!drill && (
              <div className="flex flex-wrap items-center gap-1.5">
                <select className="h-8 min-w-0 flex-1 rounded-md border bg-background px-2 text-xs" value={filter} aria-label={t("dStatus")}
                  onChange={(e) => { setFilter(e.target.value as Filter); setSelected(null); }}>
                  <option value="open">{t("needsAnswer")} ({fmtNum((ws.escalated ?? 0) + (ws.drafted ?? 0) + (ws.new ?? 0))})</option>
                  <option value="escalated">{t("m_escalated")} ({fmtNum(ws.escalated ?? 0)})</option>
                  <option value="drafted">{t("m_drafted")} ({fmtNum(ws.drafted ?? 0)})</option>
                  <option value="answered">{t("m_answered")}</option>
                  <option value="closed">{t("m_closed")}</option>
                  <option value="all">{t("all")}</option>
                </select>
                <select className="h-8 min-w-0 flex-1 rounded-md border bg-background px-2 text-xs" value={res} aria-label={t("dResolution")}
                  onChange={(e) => { setRes(e.target.value as ResFilter); setSelected(null); }}>
                  {(["any", "open", "asked", "yes", "no"] as ResFilter[]).map((v) => <option key={v} value={v}>{t(`r_${v}` as SKey)}</option>)}
                </select>
                <Button size="sm" variant={showAdv || advCount ? "default" : "outline"} className="h-8 gap-1 px-2 text-xs" onClick={() => setShowAdv(!showAdv)}
                  aria-expanded={showAdv}>
                  <SlidersHorizontal className="size-3.5" />{t("fltMore")}{advCount ? ` · ${advCount}` : ""}
                </Button>
              </div>
            )}
            {!drill && showAdv && <InboxFilters value={adv} onChange={(v) => { setAdv(v); setSelected(null); setSel(new Set()); }} t={t} />}
            {can.edit && !!shown?.length && (
              <div className="flex flex-wrap items-center gap-1.5 rounded-lg bg-muted/50 px-2 py-1.5 text-xs">
                <label className="flex items-center gap-1.5">
                  <Checkbox checked={allShown ? true : sel.size ? "indeterminate" : false}
                    onCheckedChange={() => setSel(allShown ? new Set() : new Set(shown.map((m) => m.id)))} aria-label={t("selectAll", { n: shown.length })} />
                  <span className="text-muted-foreground">{sel.size ? t("selected", { n: sel.size }) : t("selectAll", { n: shown.length })}</span>
                </label>
                {sel.size > 0 && (
                  <>
                    <Button size="sm" variant="ghost" className="h-6 px-2 text-xs text-success" disabled={bulk.isPending}
                      onClick={() => window.confirm(t("bulkConfirm", { n: sel.size, v: t("r_yes") })) && bulk.mutate({ ids: [...sel], value: "yes" }, { onSuccess: () => setSel(new Set()) })}>
                      <CircleCheck className="size-3.5" />{t("markYes")}
                    </Button>
                    <Button size="sm" variant="ghost" className="h-6 px-2 text-xs text-destructive" disabled={bulk.isPending}
                      onClick={() => window.confirm(t("bulkConfirm", { n: sel.size, v: t("r_no") })) && bulk.mutate({ ids: [...sel], value: "no" }, { onSuccess: () => setSel(new Set()) })}>
                      <CircleX className="size-3.5" />{t("markNo")}
                    </Button>
                  </>
                )}
                <span className="ml-auto tabular-nums text-muted-foreground">{shown.length}</span>
              </div>
            )}
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto">
            {list.isLoading && <div className="grid gap-2 p-3">{[0, 1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-16" />)}</div>}
            {shown?.length === 0 && <div className="p-6"><EmptyState icon={Inbox} title={t("inboxEmpty")} hint={t("inboxEmptyHint")} /></div>}
            {shown?.map((m) => (
              <div key={m.id} className={cn("relative flex border-b transition-colors hover:bg-muted/50",
                selected === m.id && "bg-primary/[0.06] before:absolute before:inset-y-0 before:left-0 before:w-0.5 before:bg-primary",
                sel.has(m.id) && "bg-primary/[0.04]")}>
              {can.edit && <span className="flex items-start pl-3 pt-4"><Checkbox checked={sel.has(m.id)} onCheckedChange={() => toggleSel(m.id)} aria-label={m.user_name} /></span>}
              <button type="button" onClick={() => setSelected(m.id)} className="flex min-w-0 flex-1 gap-3 px-3 py-3 text-left">
                <span className="relative">
                  <Initials name={m.user_name} />
                  <span className={cn("absolute -bottom-0.5 -right-0.5 size-3 rounded-full ring-2 ring-card", STATUS_DOT[m.status])} />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="flex items-baseline gap-2">
                    <span className="truncate text-sm font-medium">{m.user_name || "—"}</span>
                    <ResolutionMark r={m.resolution} t={t} />
                    <span className="ml-auto shrink-0 text-[11px] tabular-nums text-muted-foreground">{fmtDate(m.created_at)}</span>
                  </span>
                  <span className="mt-0.5 line-clamp-2 text-xs leading-snug text-muted-foreground">
                    {m.has_photo && <ImageIcon className="mr-1 inline size-3 -translate-y-px" />}
                    {m.text || m.ocr_text || t("photo")}
                  </span>
                  <span className="mt-1 flex items-center gap-1.5 text-[11px] text-muted-foreground/80">
                    <Users className="size-3 shrink-0" /><span className="truncate">{m.group_title}</span>
                    {m.stage && <span className="ml-auto shrink-0 rounded bg-muted px-1.5 py-px">{stageLabel(m.stage, t)}</span>}
                  </span>
                  {!!m.tags?.length && (
                    <span className="mt-1 flex flex-wrap gap-1">
                      {m.tags.slice(0, 4).map((k) => <span key={k} className="rounded-full bg-primary/10 px-1.5 py-px text-[10px] text-primary">{tagTitle[k] ?? k}</span>)}
                    </span>
                  )}
                </span>
              </button>
              </div>
            ))}
            {canMore && (
              <div className="p-3">
                <Button variant="outline" size="sm" className="w-full" disabled={list.isFetching}
                  onClick={() => setMore({ key: pageKey, n: limit + PAGE })}>
                  {list.isFetching && <Loader2 className="size-4 animate-spin" />}{t("loadMore")}
                </Button>
              </div>
            )}
          </div>
        </div>

        {/* suhbat */}
        <div className={cn("flex min-h-0 flex-col", !current && "hidden lg:flex")}>
          {current ? <Conversation key={current.id} m={current} t={t} onBack={() => setSelected(null)} />
            : (
              <div className="grid flex-1 place-items-center p-8 text-center">
                <div className="grid justify-items-center gap-3">
                  <span className="grid size-14 place-items-center rounded-2xl bg-muted text-muted-foreground"><MessageSquareReply className="size-6" /></span>
                  <p className="max-w-xs text-sm text-muted-foreground">{t("pickQuestion")}</p>
                </div>
              </div>
            )}
        </div>

        {/* tafsilotlar */}
        <aside className="hidden min-h-0 overflow-y-auto border-l bg-muted/20 2xl:block">
          {current ? <Details m={current} t={t} /> : <div className="p-5 text-xs text-muted-foreground">{t("detailsEmpty")}</div>}
        </aside>
      </div>
    </SupportShell>
  );
}

/** Kengaytirilgan filtrlar (yig'iladigan): sana, doira va istalgan o'lchov — konstruktor bilan bir xil hisob. */
const FILTER_DIMS = ["group", "tag", "asker", "staff", "project", "role", "territory", "topic", "category", "app", "answer", "speed"];

function InboxFilters({ value, onChange, t }: { value: Record<string, string>; onChange: (v: Record<string, string>) => void; t: ST }) {
  const base: Record<string, string> = { dataset: "questions", metrics: "count", scope: value.scope || "all" };
  if (value.from || value.to) { base.from = value.from || value.to; base.to = value.to || value.from; } else base.days = "3650";
  const opts = useQuery({ queryKey: ["support", "explore", base], queryFn: () => supportApi.explore(base), staleTime: 60_000 });
  const set = (k: string, v: string) => onChange({ ...value, [k]: v });
  return (
    <div className="grid gap-2 rounded-lg border bg-muted/30 p-2">
      <div className="grid grid-cols-2 gap-1.5">
        <label className="grid gap-0.5 text-[11px] text-muted-foreground">{t("dateFrom")}
          <Input type="date" className="h-8 text-xs" value={value.from ?? ""} onChange={(e) => set("from", e.target.value)} /></label>
        <label className="grid gap-0.5 text-[11px] text-muted-foreground">{t("dateTo")}
          <Input type="date" className="h-8 text-xs" value={value.to ?? ""} onChange={(e) => set("to", e.target.value)} /></label>
      </div>
      <select className="h-8 rounded-md border bg-background px-2 text-xs" value={value.scope || "all"} onChange={(e) => set("scope", e.target.value)}
        aria-label={t("anScope")}>
        {["all", "live", "analytics"].map((x) => <option key={x} value={x}>{t(`ex_sc_${x}` as SKey)}</option>)}
      </select>
      <div className="grid grid-cols-2 gap-1.5">
        {FILTER_DIMS.map((dim) => (
          <select key={dim} className="h-8 min-w-0 rounded-md border bg-background px-2 text-xs" value={value[`f_${dim}`] ?? ""}
            onChange={(e) => set(`f_${dim}`, e.target.value)} aria-label={t(`ex_d_${dim}` as SKey)}>
            <option value="">{t(`ex_d_${dim}` as SKey)}: {t("all")}</option>
            {(opts.data?.options[dim] ?? []).map((o) => <option key={o.key} value={o.key}>{dimLabel(t, dim, o.key, o.label)} ({o.n})</option>)}
          </select>
        ))}
      </div>
      <div className="flex justify-end">
        <Button size="sm" variant="ghost" className="h-7 text-xs" onClick={() => onChange({})}><X className="size-3.5" />{t("fltClear")}</Button>
      </div>
    </div>
  );
}

/** Teglar: bosib qo'shish / olib tashlash (qo'lda tahrir — avtomatik qayta yozilmaydi). */
function TagEditor({ m, t }: { m: SupportMessage; t: ST }) {
  const can = useCan();
  const tags = useQuery({ queryKey: ["support", "tags"], queryFn: supportApi.tags, staleTime: 5 * 60_000 });
  const [cur, setCur] = useState<string[]>(m.tags ?? []);
  const save = useSupportMutation((v: string[]) => supportApi.setTags(m.id, v), t("saved"));
  const toggle = (k: string) => {
    const next = cur.includes(k) ? cur.filter((x) => x !== k) : [...cur, k];
    setCur(next);
    save.mutate(next);
  };
  const list = (tags.data ?? []).filter((x) => x.active && (can.edit || cur.includes(x.key)));
  return (
    <div className="flex flex-wrap gap-1">
      {list.map((x) => (
        <button key={x.key} type="button" disabled={!can.edit || save.isPending} onClick={() => toggle(x.key)}
          className={cn("inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] transition-colors",
            cur.includes(x.key) ? "border-primary/50 bg-primary/10 text-primary" : "text-muted-foreground hover:bg-muted")}>
          <TagIcon className="size-3" />{x.title}
        </button>
      ))}
      {m.tags_locked && <span className="text-[10px] text-muted-foreground">· {t("tagsManual")}</span>}
    </div>
  );
}

/** Tizim belgisi: ilova (qayerda ko'rindi), manba (xato qayerdan), toifa; xodim tuzatsa — eng ishonchli belgi bo'ladi. */
function SystemLabel({ m, t }: { m: SupportMessage; t: ST }) {
  const can = useCan();
  const save = useSupportMutation((body: Parameters<typeof supportApi.setLabel>[1]) => supportApi.setLabel(m.id, body), t("saved"));
  const sel = (field: "app" | "origin" | "category", opts: readonly string[], prefix: string) => (
    <select className="h-7 rounded-md border bg-background px-1.5 text-xs disabled:opacity-70" value={m[field]}
      disabled={!can.edit || save.isPending} aria-label={t(`lbl_${field}` as SKey)}
      onChange={(e) => save.mutate({ [field]: e.target.value } as Parameters<typeof supportApi.setLabel>[1])}>
      <option value="">{t(`lbl_${field}` as SKey)}: —</option>
      {opts.map((o) => <option key={o} value={o}>{t(`lbl_${field}` as SKey)}: {t(`${prefix}${o}` as SKey)}</option>)}
    </select>
  );
  return (
    <span className="grid gap-1.5">
      <span className="flex flex-wrap gap-1">
        {sel("app", SYS_APPS, "sys_")}{sel("origin", SYS_ORIGINS, "org_")}{sel("category", SYS_CATEGORIES, "cat_")}
      </span>
      <span className="text-[11px] text-muted-foreground">
        {m.labeled_by ? t(`lb_${m.labeled_by}` as SKey) : t("lb_none")}
        {m.train != null && ` · ${m.train ? t("trainYes") : t("trainNo")}`}
      </span>
      {m.solution && <span className="text-xs"><b className="text-muted-foreground">{t("dSolution")}:</b> {m.solution}</span>}
    </span>
  );
}

/** Xodim javobiga baho (⭐ 1–5): savol egasining bahosi ko'rinadi, admin o'zinikini qo'yadi. */
function RateStaff({ m, t }: { m: SupportMessage; t: ST }) {
  const can = useCan();
  const rate = useSupportMutation((stars: number) => supportApi.rate(m.id, stars), t("saved"));
  const mine = (m.ratings ?? []).find((r) => r.source === "panel");
  return (
    <div className="grid gap-1">
      {(m.ratings ?? []).map((r, i) => (
        <div key={i} className="text-xs text-muted-foreground">{"⭐".repeat(r.stars)} · {r.staff} · {r.source === "asker" ? t("rateByAsker") : r.by}</div>
      ))}
      {can.edit && (
        <div className="flex items-center gap-0.5" aria-label={t("dRate")}>
          {[1, 2, 3, 4, 5].map((n) => (
            <button key={n} type="button" disabled={rate.isPending} onClick={() => rate.mutate(n)} title={`${n} / 5`}
              className={`text-lg leading-none transition-transform hover:scale-110 ${mine && mine.stars >= n ? "" : "opacity-30 grayscale"}`}>⭐</button>
          ))}
        </div>
      )}
    </div>
  );
}

function Details({ m, t }: { m: SupportMessage; t: ST }) {
  const row = (label: string, value: ReactNode) => (
    <div className="grid gap-0.5 border-b py-2.5 last:border-b-0">
      <div className="text-[11px] uppercase tracking-wide text-muted-foreground">{label}</div>
      <div className="text-sm">{value || "—"}</div>
    </div>
  );
  return (
    <div className="p-4">
      <div className="mb-3 flex items-center gap-3">
        <Initials name={m.user_name} className="size-11 text-sm" />
        <div className="min-w-0">
          <div className="truncate font-medium">{m.user_name || "—"}</div>
          {m.user_username && <a className="text-xs text-primary hover:underline" href={`https://t.me/${m.user_username}`} target="_blank" rel="noreferrer">@{m.user_username}</a>}
        </div>
      </div>
      {m.user_real && (m.user_real.name || m.user_real.role) && (
        <div className="mb-3 rounded-lg border border-primary/25 bg-primary/[0.04] px-3 py-2 text-xs">
          <div className="text-[11px] uppercase tracking-wide text-muted-foreground">{t("dReal")}</div>
          <div className="text-sm font-medium">{m.user_real.name || "—"}</div>
          <div className="text-muted-foreground">{[m.user_real.role, m.user_real.project, m.user_real.territory, m.user_real.phone].filter(Boolean).join(" · ")}</div>
        </div>
      )}
      <div className="rounded-lg border bg-card px-3">
        {row(t("dStatus"), <MsgBadge status={m.status} t={t} />)}
        {m.problem && row(t("dProblem"), m.problem)}
        {row(t("dResolution"), <span className="inline-flex flex-wrap items-center gap-1">
          <ResolutionMark r={m.resolution} t={t} label />
          {m.resolved_at && <span className="text-xs text-muted-foreground">· {fmtDate(m.resolved_at)}{m.resolved_by ? ` · ${m.resolved_by.startsWith("panel: ") ? `${t("byAdmin")}: ${m.resolved_by.slice(7)}` : m.resolved_by}` : ""}</span>}
        </span>)}
        {row(t("dSystem"), <SystemLabel m={m} t={t} />)}
        {row(t("dTags"), <TagEditor m={m} t={t} />)}
        {row(t("dGroup"), m.group_title)}
        {row(t("dAsked"), fmtDate(m.created_at))}
        {m.answered_at && row(t("dAnswered"), `${fmtDate(m.answered_at)}${m.answered_by ? ` · ${m.answered_by}` : ""}`)}
        {m.stage && row(t("dStage"), `${stageLabel(m.stage, t)}${m.confidence ? ` · ${m.confidence}%` : ""}`)}
        {m.entry_title && row(t("dEntry"), <Link className="text-primary hover:underline" href={`/support/knowledge?entry=${m.entry}`}>{m.entry_title}</Link>)}
        {m.staff_answers.length > 0 && row(t("staffAnswers"), m.staff_answers.length)}
        {row(t("dRate"), <RateStaff m={m} t={t} />)}
        {m.task && row(t("dTask"), <span className={m.task.status === "sent" ? "text-success" : m.task.status === "failed" ? "text-destructive" : "text-muted-foreground"}>
          {t(`ts_${m.task.status}` as SKey)} · @{m.task.assignee}{m.task.reply ? ` · ${m.task.reply.slice(0, 80)}` : ""}</span>)}
      </div>
      {m.link && (
        <Button variant="outline" size="sm" className="mt-3 w-full" asChild>
          <a href={m.link} target="_blank" rel="noreferrer"><ExternalLink className="size-4" />{t("openInTelegram")}</a>
        </Button>
      )}
    </div>
  );
}

function Bubble({ side, tone, who, at, icon, children }: {
  side: "left" | "right"; tone?: "bot" | "staff" | "clarify" | "info"; who: string; at?: string; icon?: ReactNode; children: ReactNode;
}) {
  return (
    <div className={cn("flex", side === "right" ? "justify-end" : "justify-start")}>
      <div className={cn("max-w-[85%] rounded-2xl px-3.5 py-2.5 text-sm shadow-xs",
        side === "left" ? "rounded-tl-md border bg-card" : "rounded-tr-md",
        tone === "bot" && "border border-primary/25 bg-primary/[0.08]",
        tone === "staff" && "border border-success/25 bg-success/10",
        tone === "clarify" && "border border-warning/35 bg-warning/10",
        tone === "info" && "bg-card")}>
        <div className="mb-1 flex flex-wrap items-center gap-1.5 text-[11px] text-muted-foreground">
          {icon}<span className="font-medium text-foreground/80">{who}</span>{at && <span>· {fmtDate(at)}</span>}
        </div>
        {children}
      </div>
    </div>
  );
}

function Conversation({ m, t, onBack }: { m: SupportMessage; t: ST; onBack: () => void }) {
  const can = useCan();
  const [text, setText] = useState("");
  const [save, setSave] = useState(true);
  const [approve, setApprove] = useState(false);
  const answer = useSupportMutation(() => supportApi.answer(m.id, text, save, approve), t("sent"));
  const close = useSupportMutation(() => supportApi.close(m.id));
  const resolve = useSupportMutation((v: Resolution) => supportApi.resolve(m.id, v), t("saved"));
  const wrong = useSupportMutation(() => supportApi.reviewAction(m.id, { action: "wrong" }), t("rvMarkedWrong"));
  const done = m.status === "answered" || m.status === "closed";
  const botSaid = m.answer_text && m.stage !== "panel";
  const send = () => answer.mutate(undefined, { onSuccess: () => setText("") });

  return (
    <>
      <div className="flex items-center gap-2 border-b px-3 py-2.5 sm:px-4">
        <Button size="icon" variant="ghost" className="lg:hidden" onClick={onBack} aria-label={t("back")}><ArrowLeft className="size-4" /></Button>
        <Initials name={m.user_name} className="size-8 2xl:hidden" />
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-medium">{m.user_name}{m.user_username && <span className="font-normal text-muted-foreground"> · @{m.user_username}</span>}</div>
          <div className="truncate text-xs text-muted-foreground">{m.group_title}</div>
        </div>
        {m.feedback === 1 && <ThumbsUp className="size-4 text-success" />}
        {m.feedback === -1 && <ThumbsDown className="size-4 text-destructive" />}
        <MsgBadge status={m.status} t={t} />
        {m.link && (
          <Button size="icon" variant="ghost" className="2xl:hidden" asChild>
            <a href={m.link} target="_blank" rel="noreferrer" title={t("openInTelegram")} aria-label={t("openInTelegram")}><ExternalLink className="size-4" /></a>
          </Button>
        )}
        {!done && <Button size="sm" variant="ghost" disabled={close.isPending} onClick={() => close.mutate(undefined)}><X className="size-4" /><span className="hidden sm:inline">{t("closeQ")}</span></Button>}
      </div>
      <div className="flex flex-wrap items-center gap-2 border-b bg-muted/30 px-3 py-2 text-xs sm:px-4">
        <span className="min-w-0 flex-1 basis-60">
          <span className="font-medium text-muted-foreground">{t("dProblem")}:</span> <span className="break-words">{m.problem || m.text || m.ocr_text.slice(0, 120) || t("photo")}</span>
        </span>
        <ResolutionMark r={m.resolution} t={t} label />
        <span className="flex shrink-0 gap-1">
          <Button size="sm" variant={m.resolution === "yes" ? "default" : "outline"} className="h-7 px-2 text-xs" disabled={resolve.isPending}
            onClick={() => resolve.mutate(m.resolution === "yes" ? "" : "yes")} title={m.resolution === "yes" ? t("markClear") : t("markYes")}>
            <CircleCheck className="size-3.5" />{t("markYes")}
          </Button>
          <Button size="sm" variant={m.resolution === "no" ? "destructive" : "outline"} className="h-7 px-2 text-xs" disabled={resolve.isPending}
            onClick={() => resolve.mutate(m.resolution === "no" ? "" : "no")} title={m.resolution === "no" ? t("markClear") : t("markNo")}>
            <CircleX className="size-3.5" />{t("markNo")}
          </Button>
          {m.answered_by === "bot" && (
            <Button size="sm" variant="outline" className="h-7 px-2 text-xs text-destructive" disabled={wrong.isPending}
              title={t("inboxMarkWrongHint")} onClick={() => wrong.mutate(undefined)}>
              <AlertTriangle className="size-3.5" />{t("inboxMarkWrong")}
            </Button>
          )}
        </span>
      </div>

      <div className="min-h-0 flex-1 space-y-3 overflow-y-auto bg-[radial-gradient(circle_at_1px_1px,var(--color-border)_1px,transparent_0)] bg-[length:18px_18px] p-4">
        <Bubble side="left" who={m.user_name || "—"} at={m.created_at}>
          {m.text && <p className="whitespace-pre-wrap">{m.text}</p>}
          <MediaRow items={m.media} />
          {m.ocr_text && <details className="mt-1 text-xs text-muted-foreground"><summary className="cursor-pointer">{t("ocr")}</summary><p className="mt-1 whitespace-pre-wrap">{m.ocr_text}</p></details>}
        </Bubble>
        {m.staff_answers.map((a, i) => (
          <Bubble key={i} side={a.kind === "info" || a.kind === "feedback" ? "left" : "right"}
            tone={a.kind === "feedback" ? "info" : a.kind}
            who={`${a.by} · ${t(`k_${a.kind}` as SKey)}`} at={a.at}>
            <p className="whitespace-pre-wrap">{a.text}</p>
            <MediaRow items={a.media} />
          </Bubble>
        ))}
        {botSaid && (
          <Bubble side="right" tone="bot" icon={<Sparkles className="size-3 text-primary" />}
            who={`${m.status === "answered" && m.answered_by === "bot" ? t("botAnswered") : t("botDraft")}${m.stage ? ` · ${stageLabel(m.stage, t)}` : ""}${m.confidence ? ` · ${m.confidence}%` : ""}`}>
            <p className="whitespace-pre-wrap">{m.answer_text}</p>
            {m.entry_title && (
              <Link className="mt-1.5 inline-flex items-center gap-1 text-xs text-primary hover:underline" href={`/support/knowledge?entry=${m.entry}`}>
                <BookOpen className="size-3" />{m.entry_title}
              </Link>
            )}
            {!done && <div className="mt-2"><Button size="sm" variant="outline" className="bg-background" onClick={() => setText(m.answer_text)}>{t("useDraft")}</Button></div>}
          </Bubble>
        )}
        {m.stage === "panel" && m.answer_text && (
          <Bubble side="right" tone="staff" who={`${m.answered_by} · ${t("s_panel")}`} at={m.answered_at ?? undefined}>
            <p className="whitespace-pre-wrap">{m.answer_text}</p>
          </Bubble>
        )}
      </div>

      {!done ? (
        <div className="border-t bg-card p-3">
          <div className="rounded-xl border bg-background focus-within:ring-2 focus-within:ring-ring/40">
            <Textarea value={text} onChange={(e) => setText(e.target.value)} rows={3} placeholder={t("answerPlaceholder")}
              className="resize-none border-0 bg-transparent shadow-none focus-visible:ring-0"
              onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey) && text.trim().length > 1) send(); }} />
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t px-3 py-2">
              <label className="flex items-center gap-2 text-xs"><Switch checked={save} onCheckedChange={setSave} />{t("saveToKb")}</label>
              {can.edit && save && <label className="flex items-center gap-2 text-xs"><Switch checked={approve} onCheckedChange={setApprove} />{t("approveNow")}</label>}
              <span className="ml-auto hidden text-[11px] text-muted-foreground sm:inline">Ctrl + Enter</span>
              <Button size="sm" disabled={text.trim().length < 2 || answer.isPending} onClick={send}>
                <Send className="size-4" />{t("send")}
              </Button>
            </div>
          </div>
        </div>
      ) : (
        <div className="flex items-center gap-2 border-t p-3 text-xs text-muted-foreground"><CheckCheck className="size-4 text-success" />{t("threadDone")}</div>
      )}
    </>
  );
}
