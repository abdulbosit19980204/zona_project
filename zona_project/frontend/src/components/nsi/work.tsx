"use client";

import { useInfiniteQuery, useQuery, useQueryClient, type InfiniteData } from "@tanstack/react-query";
import axios from "axios";
import { AnimatePresence, motion } from "framer-motion";
import { ChevronLeft, ChevronRight, CircleCheckBig, Download, Eye, Filter, LayoutList, RectangleHorizontal, Search, ShieldAlert, X } from "lucide-react";
import { useCallback, useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";

import { ErrorState, EmptyState } from "@/components/common/page";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { errorMessage } from "@/lib/api/client";
import { fmtNum } from "@/lib/format";
import { cn } from "@/lib/utils";

import { nsi, type Answer, type Boot, type DupCard, type Filters, type Item, type Page, type Section } from "./api";
import { Extra, ItemCard, StatusBadge, similarity, type Risk } from "./cards";
import { AskDialog, GuideButton, InfoTip, isKnown, kindOf, useTip, type Ask } from "./help";
import { KIND_OF, RULE, SEC, groupOfSection, issueLabel, useLang, useT, verdictKey } from "./i18n";
import { sendFocus, useLive, usePatchItem } from "./live";

const EMPTY: Filters = { status: "todo", issue: "", brand: "", q: "", order: "", stock: "", mine: "" };
const BULK: Partial<Record<Section, { v: string; label: string }>> = {
  goods_star: { v: "yes", label: "Hammasini «Mos» deb belgilash" }, goods_supp: { v: "yes", label: "Hammasini «Mos» deb belgilash" },
  dup_star: { v: "merge", label: "Taklif bo'yicha birlashtirish" }, dup_supp: { v: "merge", label: "Taklif bo'yicha birlashtirish" },
  units_pairs: { v: "coef", label: "Taklif qilingan koeffitsientni qo'yish" }, wh: { v: "dest", label: "Hozirgi bazada qoldirish" },
  merged_star: { v: "same", label: "Belgilanganlarni «Dubl — to'g'ri» deb saqlash" }, merged_supp: { v: "same", label: "Belgilanganlarni «Dubl — to'g'ri» deb saqlash" },
};
const selectCls = "h-10 max-w-full rounded-lg border bg-background px-2.5 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring/40 sm:h-9";

export function WarningStrip({ boot }: { boot: Boot }) {
  const t = useT();
  const lang = useLang();
  return (
    <div role="note" className="flex items-start gap-2.5 rounded-xl border border-warning/40 bg-warning/10 px-3.5 py-2.5 text-[13px] leading-snug">
      <ShieldAlert className="mt-0.5 size-4 shrink-0 text-warning" />
      <p><b>{t("Ogohlantirish")}.</b> {boot.warning[lang]}</p>
    </div>
  );
}

function Ring({ value }: { value: number }) {
  const r = 20;
  const len = 2 * Math.PI * r;
  return (
    <svg viewBox="0 0 48 48" className="size-12 shrink-0 -rotate-90" role="img" aria-label={`${Math.floor(value * 100)}%`}>
      <circle cx="24" cy="24" r={r} fill="none" strokeWidth="5" className="stroke-muted" />
      <motion.circle cx="24" cy="24" r={r} fill="none" strokeWidth="5" strokeLinecap="round" className="stroke-success" strokeDasharray={len}
        initial={false} animate={{ strokeDashoffset: len * (1 - value) }} transition={{ duration: 0.5 }} />
      <text x="24" y="24" textAnchor="middle" dominantBaseline="central" transform="rotate(90 24 24)" className="fill-foreground font-mono text-[11px] font-semibold">{Math.floor(value * 100)}%</text>
    </svg>
  );
}

export function WorkPage({ section, boot, openId, go }: { section: Section; boot: Boot; openId: number | null; go: (s: Section, id?: number) => void }) {
  const t = useT();
  const lang = useLang();
  const qc = useQueryClient();
  const patch = usePatchItem();
  const edit = boot.me.edit.includes(section) && boot.me.acked;
  const [f, setF] = useState<Filters>(EMPTY);
  const [view, setView] = useState<"card" | "list">("card");
  const [idx, setIdx] = useState(0);
  const [sel, setSel] = useState<Set<number>>(new Set());
  const [showFilters, setShowFilters] = useState(false);
  const [ask, setAsk] = useState<{ verdict: string; label: string } | null>(null);
  const [pending, setPending] = useState<Ask | null>(null);
  const tip = useTip();
  const [saving, setSaving] = useState(0);
  const [busy, setBusy] = useState(false);
  const top = useRef<HTMLDivElement>(null);
  const dq = useDeferredValue(f.q);
  const filters = useMemo(() => ({ ...f, q: dq }), [f, dq]);
  const key = useMemo(() => ["nsi", "items", section, filters] as const, [section, filters]);

  const list = useInfiniteQuery({
    queryKey: key, initialPageParam: 1, staleTime: 60_000, placeholderData: undefined,
    queryFn: ({ pageParam }) => nsi.items(section, filters, pageParam),
    getNextPageParam: (last, pages) => (last.page * last.size < pages[0].count ? last.page + 1 : undefined),
  });
  const facets = useQuery({ queryKey: ["nsi", "facets", section], queryFn: () => nsi.facets(section), staleTime: 30_000 });
  const single = useQuery({ queryKey: ["nsi", "item", openId], queryFn: () => nsi.item(openId!), enabled: !!openId, staleTime: 5_000 });

  const rows = useMemo(() => {
    const seen = new Set<number>();
    return (list.data?.pages.flatMap((p) => p.results) ?? []).filter((x) => !seen.has(x.id) && seen.add(x.id));
  }, [list.data]);
  const todo = f.status === "todo" || f.status === "open" || f.status === "later" || f.status === "recheck";
  // navbatda qaror qilingan yozuv ko'rinmaydi; boshqa filtrda joyida qoladi
  const queue = useMemo(() => (todo ? rows.filter((x) => (f.status === "todo" ? x.status === "open" || x.status === "recheck" : x.status === f.status)) : rows), [rows, todo, f.status]);
  const at = Math.min(idx, Math.max(0, queue.length - 1));
  const item: Item | undefined = openId ? single.data : queue[at];
  const c = facets.data?.counts ?? boot.counts[section];
  const left = list.data ? Math.max(0, list.data.pages[0].count - (rows.length - queue.length)) : 0;

  const set = (p: Partial<Filters>) => {
    setF((o) => ({ ...o, ...p }));
    setIdx(0);
    setSel(new Set());
    if (openId) go(section);
  };

  // oxiriga yaqinlashganda keyingi sahifa: navbatdan chiqqanlar siljitgani uchun qayta yuklanadi
  const { hasNextPage, isFetchingNextPage, isFetching, fetchNextPage, refetch } = list;
  useEffect(() => {
    if (!hasNextPage || isFetchingNextPage || isFetching || view !== "card" || queue.length - at > 8 || saving) return;
    if (rows.length !== queue.length) void refetch();
    else void fetchNextPage();
  }, [hasNextPage, isFetchingNextPage, isFetching, fetchNextPage, refetch, queue.length, rows.length, at, view, saving]);

  const id = item?.id;
  useEffect(() => {
    if (!id || view !== "card") return;
    sendFocus(section, id);
    const iv = setInterval(() => sendFocus(section, id), 30_000);
    return () => clearInterval(iv);
  }, [id, section, view]);
  useEffect(() => () => sendFocus(section, 0), [section]);
  const others = useLive((s) => (id ? s.who[id] : undefined));

  const refresh = useCallback(() => {
    void qc.invalidateQueries({ queryKey: ["nsi", "facets", section] });
    void qc.invalidateQueries({ queryKey: ["nsi", "boot"] });
  }, [qc, section]);

  const undo = useCallback(async (body: { history?: number; bulk?: string }) => {
    try {
      const r = await nsi.undo(body);
      toast.success(`${t("Qaytarildi")}${r.ok > 1 ? `: ${r.ok}` : ""}`);
      void qc.invalidateQueries({ queryKey: ["nsi", "items", section] });
      void qc.invalidateQueries({ queryKey: ["nsi", "item"] });
      refresh();
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }, [qc, refresh, section, t]);

  const save = useCallback(async (verdict: string, answer: Answer = {}, comment = "") => {
    if (!item || busy) return;
    const before = item;
    setSaving((x) => x + 1);
    setBusy(true);
    setTimeout(() => setBusy(false), 220);  // bitta bosish ikkinchi kartaga o'tib ketmasin
    try {
      const r = await nsi.decide(before, verdict, answer, comment);
      patch(r.item);
      if (!openId && !todo) setIdx((x) => Math.min(x + 1, queue.length - 1));
      top.current?.scrollIntoView({ block: "start" });
      const n = boot.today + 1;
      qc.setQueryData<Boot>(["nsi", "boot"], (o) => o && ({ ...o, today: o.today + 1 }));
      toast.success(n % 50 === 0 ? t("Ajoyib! Bugun {n} ta", { n }) : t("Saqlandi"), {
        id: "nsi-saved", duration: 5000, description: before.title,
        action: r.history ? { label: t("Bekor qilish"), onClick: () => void undo({ history: r.history! }) } : undefined,
      });
      refresh();
      if (before.data.cards) void qc.invalidateQueries({ queryKey: ["nsi", "items", before.section.endsWith("_star") ? "goods_star" : "goods_supp"], refetchType: before.section.startsWith("goods") ? "active" : "none" });
    } catch (e) {
      if (axios.isAxiosError(e) && e.response?.status === 409 && e.response.data?.item) patch(e.response.data.item as Item);
      toast.error(t("Saqlanmadi"), { description: errorMessage(e) });
    } finally {
      setSaving((x) => x - 1);
    }
  }, [item, busy, patch, openId, todo, queue.length, boot.today, qc, t, refresh, undo]);

  // birinchi bosishda amal nima qilishi tushuntiriladi; shubhali birlashtirishda — har safar so'raladi
  const decide = useCallback((verdict: string, answer: Answer = {}, comment = "") => {
    if (!item || busy) return;
    const kind = kindOf(section, !!item.data.cards);
    const run = () => void save(verdict, answer, comment);
    let warn = "";
    if (verdict === "merge") {
      const cards = (item.data.cards as DupCard[]).filter((x) => !(answer.out ?? []).includes(x.code));
      const main = cards.find((x) => x.code === answer.main);
      const worst = main ? Math.round(Math.min(...cards.map((x) => similarity(x.name, main.name))) * 100) : 100;
      const risk = ((item.data.risk ?? []) as Risk[]).filter((r) => !r.codes.some((x) => (answer.out ?? []).includes(x)));
      if (risk.length) warn = t("Bu guruh 5-faylda shubhali: {w}. Bitta tovar ekaniga ishonchingiz komilmi?", { w: risk[0].why });
      else if (worst < 60) warn = t("Nomlar juda farq qiladi ({n}%). Bitta tovar ekaniga ishonchingiz komilmi?", { n: worst });
    }
    if (verdict === "later" || verdict === "reopen" || (!warn && isKnown(boot.me.id, `${kind}:${verdict}`))) run();
    else setPending({ kind, verdict, warn, always: !!warn, run });
  }, [item, busy, section, save, boot.me.id, t]);

  const move = useCallback((d: number) => {
    setIdx(Math.max(0, Math.min(queue.length - 1, at + d)));
    top.current?.scrollIntoView({ block: "start" });
  }, [queue.length, at]);
  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      if (view !== "card" || openId || (e.target as HTMLElement).closest("input,textarea,select,[role=dialog]")) return;
      if (e.key === "ArrowLeft") move(-1);
      if (e.key === "ArrowRight") move(1);
    };
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  }, [move, view, openId]);

  const chosen = rows.filter((x) => sel.has(x.id));
  const runBulk = async (verdict: string) => {
    setAsk(null);
    setSaving((x) => x + 1);
    try {
      const r = await nsi.bulk(section, verdict, chosen.slice(0, 500));
      toast.success(t("{n} ta saqlandi", { n: r.ok }), {
        duration: 10_000, description: r.skipped_count ? `${t("{n} ta o'tkazib yuborildi", { n: r.skipped_count })}: ${r.skipped[0]?.why ?? ""}` : undefined,
        action: r.bulk ? { label: t("Bekor qilish"), onClick: () => void undo({ bulk: r.bulk }) } : undefined,
      });
      setSel(new Set());
      await qc.invalidateQueries({ queryKey: ["nsi", "items", section] });
      refresh();
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setSaving((x) => x - 1);
    }
  };

  const chips: { v: string; label: string; n: number }[] = [
    { v: "todo", label: t("Qilinmagan"), n: c.open + c.recheck }, { v: "done", label: t("Qilingan"), n: c.done }, { v: "later", label: t("Keyinroq"), n: c.later },
    ...(c.recheck ? [{ v: "recheck", label: t("Qayta ko'rish"), n: c.recheck }] : []), { v: "", label: t("Hammasi"), n: c.total },
  ];
  const active = [f.issue, f.brand, f.stock, f.mine, f.order].filter(Boolean).length;
  const bulk = BULK[section];

  return (
    <div className="mx-auto w-full max-w-6xl">
      <div ref={top} className="scroll-mt-24" />
      <div className="mb-3 flex flex-wrap items-center gap-2 sm:gap-3">
        <Ring value={c.total ? c.done / c.total : 0} />
        <div className="min-w-[70%] flex-1 sm:min-w-0">
          <h1 className="truncate text-xl font-semibold tracking-tight">{SEC[section]}<span className="ml-2 text-sm font-normal text-muted-foreground">{t(groupOfSection(section))}</span></h1>
          <p className="truncate text-sm text-muted-foreground">{fmtNum(c.done)} / {section.startsWith("dup_") ? t("{n} guruh", { n: fmtNum(c.total) }) : fmtNum(c.total)}{c.cards > c.total && ` (${t("{n} karta", { n: fmtNum(c.cards) })})`} · {t("{n} qoldi", { n: fmtNum(c.total - c.done) })} · {t("Bugun: {n}", { n: boot.today })}{saving > 0 && ` · ${t("Saqlanmoqda…")}`}</p>
          {RULE[section] && <p className="line-clamp-2 text-xs text-muted-foreground" title={t(RULE[section]!)}>{t(RULE[section]!)}</p>}
        </div>
        {!boot.me.edit.includes(section) && <span className="hidden items-center gap-1.5 text-xs text-muted-foreground sm:flex"><Eye className="size-4" />{t("Faqat ko'rish")}</span>}
        <FileMenu section={section} />
        <GuideButton kind={kindOf(section, section.startsWith("dup_"))} />
        <div className="flex rounded-lg border p-0.5">
          {([["card", RectangleHorizontal, "Karta"], ["list", LayoutList, "Ro'yxat"]] as const).map(([v, Icon, label]) => (
            <button key={v} type="button" onClick={() => { setView(v); if (openId) go(section); }} aria-pressed={view === v} aria-label={t(label)} title={tip(v)}
              className={cn("grid h-9 w-10 place-items-center rounded-md text-muted-foreground sm:h-8", view === v && "bg-accent text-primary")}><Icon className="size-4" /></button>
          ))}
        </div>
      </div>
      <WarningStrip boot={boot} />

      <div className="sticky top-0 z-10 -mx-4 mt-3 bg-background/95 px-4 py-2 backdrop-blur sm:-mx-6 sm:px-6 lg:-mx-8 lg:px-8">
        <div className="flex items-center gap-2">
          <div className="-mx-1 flex min-w-0 flex-1 gap-1.5 overflow-x-auto px-1 [scrollbar-width:none]">
            {chips.map((x) => (
              <button key={x.v} type="button" onClick={() => set({ status: x.v })} aria-pressed={f.status === x.v}
                className={cn("inline-flex h-10 shrink-0 items-center gap-1.5 rounded-full border px-3.5 text-sm transition-colors sm:h-9",
                  f.status === x.v ? "border-primary bg-primary text-primary-foreground" : "bg-card hover:border-primary/40")}>
                {x.label}<span className="font-mono text-xs opacity-75">{fmtNum(x.n)}</span>
              </button>
            ))}
            <InfoTip k="status" className="self-center" />
          </div>
          <Button type="button" variant={showFilters || active || f.q ? "secondary" : "outline"} className="h-10 shrink-0 sm:h-9" onClick={() => setShowFilters(!showFilters)} aria-expanded={showFilters} title={tip("filters")}>
            <Filter /><span className="hidden sm:inline">{t("Filtrlar")}</span>{active > 0 && <span className="font-mono text-xs">{active}</span>}
          </Button>
        </div>
        <AnimatePresence initial={false}>
          {showFilters && (
            <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={{ duration: 0.15 }} className="overflow-hidden">
              <div className="flex flex-wrap gap-2 pt-2">
                <div className="relative w-full sm:w-72">
                  <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
                  <Input value={f.q} onChange={(e) => set({ q: e.target.value })} placeholder={t("Qidirish: kod, nom, artikul")} className="h-10 pl-9 text-base sm:h-9 sm:text-sm" />
                </div>
                {(facets.data?.issues.length ?? 0) > 1 && (
                  <select aria-label={t("Barcha turlar")} className={selectCls} value={f.issue} onChange={(e) => set({ issue: e.target.value })}>
                    <option value="">{t("Barcha turlar")}</option>
                    {facets.data!.issues.map((x) => <option key={x.issue || "none"} value={x.issue || "none"}>{issueLabel(x.issue, lang)} — {x.done}/{x.n}</option>)}
                  </select>
                )}
                {(facets.data?.brands.length ?? 0) > 1 && (
                  <select aria-label={t("Barcha brendlar")} className={selectCls} value={f.brand} onChange={(e) => set({ brand: e.target.value })}>
                    <option value="">{t("Barcha brendlar")}</option>
                    {facets.data!.brands.map((x) => <option key={x.brand} value={x.brand}>{x.brand} — {x.done}/{x.n}</option>)}
                  </select>
                )}
                <select aria-label={t("Navbat bo'yicha")} className={selectCls} value={f.order} onChange={(e) => set({ order: e.target.value })}>
                  <option value="">{t("Navbat bo'yicha")}</option><option value="name">{t("Nomi bo'yicha")}</option><option value="row">{t("Fayl tartibida")}</option><option value="recent">{t("Oxirgi qarorlar")}</option>
                </select>
                <label className="flex h-10 items-center gap-2 text-sm sm:h-9"><Checkbox checked={f.stock === "1"} onCheckedChange={(v) => set({ stock: v ? "1" : "" })} />{t("Faqat qoldig'i bor")}</label>
                <label className="flex h-10 items-center gap-2 text-sm sm:h-9"><Checkbox checked={f.mine === "1"} onCheckedChange={(v) => set({ mine: v ? "1" : "" })} />{t("Men qilganlar")}</label>
                <Button type="button" variant="ghost" className="h-10 sm:h-9" onClick={() => set({ ...EMPTY, status: f.status })}><X />{t("Tozalash")}</Button>
                <InfoTip k="filters" className="self-center" />
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      <div className="mt-2 pb-6">
        {list.isError ? <ErrorState title={t("Yuklanmadi")} hint={errorMessage(list.error)} onRetry={() => void list.refetch()} retryLabel={t("Qayta urinish")} />
          : list.isPending || (openId && single.isPending) ? <div className="grid gap-3 lg:grid-cols-2"><Skeleton className="h-56" /><Skeleton className="h-56" /></div>
          : view === "list" && !openId ? (
            <>
              {edit && (
                <div className="mb-2 flex flex-wrap items-center gap-2 text-sm">
                  <Button type="button" variant="outline" className="h-10 sm:h-8" onClick={() => setSel(sel.size ? new Set() : new Set(rows.slice(0, 500).map((x) => x.id)))}>{sel.size ? t("Tozalash") : t("Ko'ringanlarini tanlash")}</Button>
                  {sel.size > 0 && (
                    <>
                      <span className="text-muted-foreground">{t("{n} ta tanlandi", { n: sel.size })}</span>
                      {bulk && <Button type="button" className="h-10 sm:h-8" onClick={() => setAsk({ verdict: bulk.v, label: t(bulk.label) })}>{t(bulk.label)}</Button>}
                      {bulk && <InfoTip k="bulk" />}
                      <Button type="button" variant="ghost" className="h-10 sm:h-8" onClick={() => void runBulk("later")}>{t("Keyinroqqa")}</Button>
                    </>
                  )}
                </div>
              )}
              <div className="overflow-hidden rounded-xl border bg-card">
                {rows.map((x, i) => <Row key={x.id} item={x} edit={edit} checked={sel.has(x.id)} onCheck={() => setSel((o) => { const z = new Set(o); if (!z.delete(x.id)) z.add(x.id); return z; })}
                  onOpen={() => { if (queue[i]?.id === x.id) { setIdx(i); setView("card"); } else go(section, x.id); }} />)}
                {rows.length === 0 && <div className="p-8 text-center text-sm text-muted-foreground">{t("Topilmadi")}</div>}
              </div>
              {list.hasNextPage && <Button type="button" variant="outline" className="mt-3 h-11 w-full" disabled={list.isFetchingNextPage} onClick={() => void list.fetchNextPage()}>{t("Yana ko'rsatish")} <span className="text-muted-foreground">{fmtNum(rows.length)} / {fmtNum(list.data.pages[0].count)}</span></Button>}
            </>
          ) : !item ? (
            <motion.div initial={{ opacity: 0, scale: 0.97 }} animate={{ opacity: 1, scale: 1 }}>
              <EmptyState icon={CircleCheckBig} title={t(c.total && c.total === c.done ? "Hammasi bajarildi" : "Bu filtr bo'yicha yozuv qolmadi")}
                action={active || f.q ? <Button type="button" variant="outline" onClick={() => set({ ...EMPTY })}>{t("Filtrni tozalash")}</Button> : undefined} />
            </motion.div>
          ) : (
            <>
              <div className="mb-3 flex items-center gap-2 text-sm">
                {openId ? <Button type="button" variant="ghost" className="h-10 sm:h-8" onClick={() => go(section)}><X />{t("Yopish")}</Button> : (
                  <>
                    <Button type="button" variant="outline" size="icon" className="size-10 sm:size-8" disabled={at <= 0} onClick={() => move(-1)} aria-label={t("Oldingi")}><ChevronLeft /></Button>
                    <span className="min-w-16 text-center font-mono text-xs text-muted-foreground">{fmtNum(at + 1)} / {fmtNum(left)}</span>
                    <Button type="button" variant="outline" size="icon" className="size-10 sm:size-8" disabled={at >= queue.length - 1} onClick={() => move(1)} aria-label={t("Keyingi")}><ChevronRight /></Button>
                    <InfoTip k="nav" />
                  </>
                )}
                {others?.length ? <span className="inline-flex min-w-0 items-center gap-1.5 truncate rounded-full bg-violet/12 px-2.5 py-1 text-xs text-violet"><Eye className="size-3.5 shrink-0" />{t("Ko'ryapti: {n}", { n: others.map((x) => x.user).join(", ") })}</span> : null}
                <span className="ml-auto flex items-center gap-2"><span className="hidden text-xs text-muted-foreground sm:inline">{item.by}</span><StatusBadge item={item} t={t} /></span>
              </div>
              <AnimatePresence mode="popLayout" initial={false}>
                <motion.div key={item.id} initial={{ opacity: 0, x: 24 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -24 }} transition={{ duration: 0.16 }} className="space-y-3">
                  <ItemCard key={`${item.id}:${item.version}`} item={item} decide={decide} edit={edit} />
                  <Extra item={item} open={go} />
                </motion.div>
              </AnimatePresence>
            </>
          )}
      </div>

      <AskDialog ask={pending} uid={boot.me.id} onClose={() => setPending(null)} />
      <Dialog open={!!ask} onOpenChange={(v) => { if (!v) setAsk(null); }}>
        <DialogContent>
          <DialogHeader><DialogTitle>{t("To'plam bilan saqlash")}</DialogTitle>
            <DialogDescription>{t("{n} ta yozuvga «{v}» qo'yiladi. Har birini ko'rib chiqqaningizni tasdiqlaysizmi?", { n: Math.min(sel.size, 500), v: ask ? t(verdictKey(ask.verdict)) : "" })}</DialogDescription></DialogHeader>
          <WarningStrip boot={boot} />
          <DialogFooter><Button variant="outline" className="h-11" onClick={() => setAsk(null)}>{t("Bekor qilish")}</Button><Button className="h-11" onClick={() => ask && void runBulk(ask.verdict)}>{t("Ha, tasdiqlayman")}</Button></DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function FileMenu({ section }: { section: Section }) {
  const t = useT();
  const [busy, setBusy] = useState(false);
  const get = async (what: "original" | "export") => {
    setBusy(true);
    try {
      await nsi.export(KIND_OF(section), what);
    } catch {
      toast.error(t("Yuklanmadi"));
    } finally {
      setBusy(false);
    }
  };
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild><Button type="button" variant="outline" className="h-10 shrink-0 sm:h-9" disabled={busy} aria-label={t("Faylni yuklab olish")} title={t("Faylni yuklab olish")}><Download className={cn(busy && "animate-pulse")} /><span className="hidden md:inline">Excel</span></Button></DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-52">
        <DropdownMenuItem className="min-h-10" onSelect={() => void get("original")}>{t("Asl fayl")}</DropdownMenuItem>
        <DropdownMenuItem className="min-h-10" onSelect={() => void get("export")}>{t("Qarorlar bilan")}</DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function Row({ item, edit, checked, onCheck, onOpen }: { item: Item; edit: boolean; checked: boolean; onCheck: () => void; onOpen: () => void }) {
  const t = useT();
  const lang = useLang();
  const d = item.data;
  const second = item.data.cards ? `${(d.cards as unknown[]).length} × ${String(d.ref)}`
    : [String(d["Наименование ДМС"] ?? "") !== item.title ? d["Наименование ДМС"] : "", d["Основная: наименование"] && `→ ${String(d["Основная: наименование"])}`, d["Ед. Бух"], d["Ед. ДМС"]].filter(Boolean).join(" · ");
  return (
    <div className={cn("flex items-center gap-3 border-b px-3 py-2.5 last:border-0 hover:bg-muted/50 [contain-intrinsic-size:auto_64px] [content-visibility:auto]", checked && "bg-primary/6")}>
      {edit && <label className="-m-2 grid size-10 shrink-0 place-items-center"><Checkbox checked={checked} onCheckedChange={onCheck} aria-label={item.title} /></label>}
      <button type="button" onClick={onOpen} className="min-w-0 flex-1 text-left">
        <div className="truncate text-sm font-medium">{item.title}</div>
        <div className="truncate text-xs text-muted-foreground"><span className="font-mono">{item.section.startsWith("goods") && !item.data.cards ? item.key : ""}</span> {second}</div>
      </button>
      {item.issue && <span className="hidden shrink-0 text-xs text-warning lg:block">{issueLabel(item.issue, lang)}</span>}
      <span className="hidden w-24 shrink-0 text-right font-mono text-xs text-muted-foreground sm:block">{fmtNum(item.weight)}</span>
      <StatusBadge item={item} t={t} />
    </div>
  );
}

export type { InfiniteData, Page };
