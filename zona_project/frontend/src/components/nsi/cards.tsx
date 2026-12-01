"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Check, Clock, Copy, Link2, Plus, RotateCcw, Search, Star, TriangleAlert, X } from "lucide-react";
import { useDeferredValue, useEffect, useMemo, useState, type ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { fmtDT, fmtNum } from "@/lib/format";
import { cn } from "@/lib/utils";

import { InfoTip, actHelp, kindOf, useTip, type Kind } from "./help";
import { nsi, type Answer, type Detail, type DupCard, type Item, type RefRow } from "./api";
import { ACTIONS, SEC, STATUS, issueLabel, useLang, useT, verdictKey, type T } from "./i18n";

export type Decide = (verdict: string, answer?: Answer, comment?: string) => void;
const s = (v: unknown) => (v === null || v === undefined ? "" : String(v));
const n = (v: unknown) => (typeof v === "number" ? v : Number(s(v).replace(",", ".")) || 0);

/* ------------------------------------------------------------------ matn farqi */
const norm = (w: string) => w.toLowerCase().replace(/ё/g, "е").replace(/[«»"'`.,;:()]/g, "");
/** «шт», «шт.», «туба=1 шт.» — bitta birlik (server bilan bir xil qoida: unit_key). */
function unitKey(u: string) {
  const k = u.toLowerCase().replace(/[\s.]/g, "");
  return /^[^=]*=1(\D+)$/.exec(k)?.[1] ?? k;
}
const words = (t: string) => t.split(/(\s+)/);
function keySet(t: string) {
  return new Set(words(t).map(norm).filter(Boolean));
}
export function similarity(a: string, b: string): number {
  const x = keySet(a);
  const y = keySet(b);
  if (!x.size || !y.size) return 0;
  let c = 0;
  x.forEach((w) => { if (y.has(w)) c += 1; });
  return (2 * c) / (x.size + y.size);
}
/** Boshqa nomda yo'q so'zlar belgilanadi; raqamli (hajm, ton, gramm) — kuchliroq. */
export function DiffText({ text, other, className }: { text: string; other: string; className?: string }) {
  const set = useMemo(() => keySet(other), [other]);
  return (
    <span className={className}>
      {words(text).map((w, i) => {
        const k = norm(w);
        if (!k || !other || set.has(k)) return <span key={i}>{w}</span>;
        return <mark key={i} className={cn("rounded px-0.5 text-inherit", /\d/.test(k) ? "bg-warning/30 font-semibold" : "bg-primary/12")}>{w}</mark>;
      })}
    </span>
  );
}

/* ------------------------------------------------------------------ umumiy qismlar */
export function StatusBadge({ item, t }: { item: Pick<Item, "status" | "verdict">; t: T }) {
  const tone = { open: "bg-muted text-muted-foreground", done: "bg-success/12 text-success", later: "bg-warning/15 text-warning", recheck: "bg-destructive/12 text-destructive" }[item.status];
  return <Badge variant="outline" className={cn("border-transparent", tone)}>{item.status === "done" && item.verdict ? t(verdictKey(item.verdict)) : t(STATUS[item.status])}</Badge>;
}

function CopyCode({ code }: { code: string }) {
  return (
    <button type="button" onClick={() => void navigator.clipboard?.writeText(code)} className="group inline-flex items-center gap-1 font-mono text-[13px] hover:text-primary" title={code}>
      {code || "—"}<Copy className="size-3 text-muted-foreground opacity-0 transition-opacity group-hover:opacity-100" />
    </button>
  );
}

function Field({ label, children, tone }: { label: string; children: ReactNode; tone?: "ok" | "bad" }) {
  return (
    <div className="min-w-0">
      <div className="text-[11px] text-muted-foreground">{label}</div>
      <div className={cn("mt-0.5 break-words text-sm", tone === "ok" && "text-success", tone === "bad" && "font-medium text-warning")}>{children}</div>
    </div>
  );
}

function Panel({ tag, tone, children, className }: { tag: string; tone: "a" | "b"; children: ReactNode; className?: string }) {
  return (
    <div className={cn("relative rounded-xl border bg-card p-4 sm:p-5", className)}>
      <span className={cn("mb-3 inline-flex rounded-md px-2 py-0.5 text-[11px] font-semibold", tone === "a" ? "bg-primary/12 text-primary" : "bg-violet/12 text-violet")}>{tag}</span>
      {children}
    </div>
  );
}

function Pill({ ok, children }: { ok: boolean; children: ReactNode }) {
  return (
    <span className={cn("inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium", ok ? "bg-success/12 text-success" : "bg-warning/15 text-warning")}>
      {ok ? <Check className="size-3.5" /> : <TriangleAlert className="size-3.5" />}{children}
    </span>
  );
}

export function IssueBanner({ item }: { item: Item }) {
  const lang = useLang();
  const raw = s(item.data["Что проверить"] ?? item.data["Замечание"]);
  if (!item.issue) return null;
  return (
    <div className="flex items-start gap-2 rounded-lg bg-warning/10 px-3 py-2 text-sm">
      <TriangleAlert className="mt-0.5 size-4 shrink-0 text-warning" />
      <div className="min-w-0"><span className="font-medium">{issueLabel(item.issue, lang)}</span>{raw && <span className="text-muted-foreground"> · {raw}</span>}</div>
    </div>
  );
}

/** Ma'lumotnomadan qidirib tanlash (DMS / Бух tovari, ombor, bo'linma). */
export function Lookup({ open, onOpenChange, kind, base = "", title, initial = "", onPick }: {
  open: boolean; onOpenChange: (v: boolean) => void; kind: string; base?: string; title: string; initial?: string; onPick: (r: RefRow) => void;
}) {
  const t = useT();
  const [q, setQ] = useState(initial);
  const dq = useDeferredValue(q);
  useEffect(() => { if (open) setQ(initial); }, [open, initial]);  // eslint-disable-line react-hooks/set-state-in-effect
  const r = useQuery({ queryKey: ["nsi", "lookup", kind, base, dq], queryFn: () => nsi.lookup(kind, dq, base), enabled: open, staleTime: 60_000 });
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex max-h-[85dvh] flex-col gap-3 sm:max-w-xl">
        <DialogHeader><DialogTitle>{title}</DialogTitle></DialogHeader>
        <div className="relative">
          <Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("Kod, nom yoki artikul")} className="h-11 pl-9 text-base sm:text-sm" />
        </div>
        <div className="min-h-40 flex-1 overflow-y-auto rounded-lg border">
          {r.data?.length === 0 && <div className="p-6 text-center text-sm text-muted-foreground">{t("Topilmadi")}</div>}
          {r.data?.map((x) => (
            <button key={x.kind + x.code + x.name} type="button" onClick={() => { onPick(x); onOpenChange(false); }}
              className="flex w-full flex-col gap-0.5 border-b px-3 py-2.5 text-left last:border-0 hover:bg-muted active:bg-muted">
              <span className="text-sm">{x.name}</span>
              <span className="font-mono text-xs text-muted-foreground">{[x.code, x.art, x.unit, x.base, kind.includes(",") ? x.kind.toUpperCase() : ""].filter(Boolean).join(" · ")}</span>
            </button>
          ))}
        </div>
      </DialogContent>
    </Dialog>
  );
}

/** Pastki amallar paneli: telefonda ekran ostiga yopishadi, barmoq bilan bosishga qulay. */
export function Actions({ children }: { children: ReactNode }) {
  return (
    <div className="sticky -bottom-5 z-20 -mx-4 mt-4 border-t bg-background/95 px-4 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-3 backdrop-blur sm:-mx-6 sm:px-6 lg:static lg:mx-0 lg:border-0 lg:bg-transparent lg:px-0 lg:pb-0 lg:backdrop-blur-none">
      <div className="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap">{children}</div>
    </div>
  );
}
export function Act({ k, v, kind, tone = "outline", icon, children, onClick, className, disabled, why }: {
  k?: string; v?: string; kind?: Kind; tone?: "ok" | "outline" | "bad" | "quiet"; icon?: ReactNode; children: ReactNode; onClick: () => void; className?: string;
  disabled?: boolean; why?: string;
}) {
  const lang = useLang();
  const h = kind && v ? actHelp(kind, v) : undefined;
  const hint = disabled && why ? why : h?.hint[lang];
  return (
    <Button type="button" variant={tone === "quiet" ? "ghost" : tone === "bad" ? "destructive" : tone === "ok" ? "default" : "outline"} onClick={onClick} disabled={disabled}
      title={h ? `${h.text[lang]}` : undefined}
      className={cn("h-auto min-h-14 min-w-0 justify-start gap-2.5 px-3 py-2 text-left whitespace-normal sm:min-w-44 sm:max-w-64 sm:px-4", tone === "ok" && "bg-success text-white hover:bg-success/85", className)}>
      {icon}
      <span className="min-w-0 flex-1">
        <span className="block text-sm leading-tight">{children}</span>
        {hint && <span className={cn("mt-0.5 block text-[11px] leading-snug font-normal", tone === "ok" ? "text-white/85" : "text-muted-foreground")}>{hint}</span>}
      </span>
      {k && <kbd className="hidden shrink-0 rounded border border-current/25 px-1.5 font-mono text-[10px] opacity-70 lg:inline">{k}</kbd>}
    </Button>
  );
}

function Comment({ value, onChange, disabled }: { value: string; onChange: (v: string) => void; disabled: boolean }) {
  const t = useT();
  if (disabled) return value ? <p className="rounded-lg bg-muted px-3 py-2 text-sm">{value}</p> : null;
  return <div className="flex items-start gap-1"><Textarea value={value} maxLength={500} onChange={(e) => onChange(e.target.value)} placeholder={t("Izoh (ixtiyoriy)")} rows={1} className="min-h-10 text-base sm:text-sm" /><InfoTip k="comment" className="mt-2" side="left" /></div>;
}

/** Klaviatura: 1–4 amallar. Matn yozilayotganda va oynalar ochiqda ishlamaydi. */
function useKeys(map: Record<string, (() => void) | undefined>, enabled: boolean) {
  useEffect(() => {
    if (!enabled) return;
    const on = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement;
      if (e.ctrlKey || e.metaKey || e.altKey || e.repeat || el.closest("input,textarea,select,[contenteditable],[role=dialog],[role=listbox]")) return;
      const fn = map[e.key];
      if (fn) {
        e.preventDefault();
        fn();
      }
    };
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  });
}

interface CardProps { item: Item; decide: Decide; edit: boolean }

function Reopen({ item, decide }: { item: Item; decide: Decide }) {
  const kind = kindOf(item.section, !!item.data.cards);
  const t = useT();
  return item.status === "open" ? null : <Act v="reopen" kind={kind} tone="quiet" icon={<RotateCcw />} onClick={() => decide("reopen", {}, item.comment)}>{t("Qaytadan ochish")}</Act>;
}

/* ------------------------------------------------------------------ tovar juftligi */
function GoodsCard({ item, decide, edit }: CardProps) {
  const t = useT();
  const [c, setC] = useState(item.comment);
  const [find, setFind] = useState(false);
  const d = item.data;
  const base = SEC[item.section];
  const nameA = s(d["Наименование Бух"]);
  const nameB = s(d["Наименование ДМС"]);
  const artA = s(d["Артикул Бух"]);
  const artB = s(d["Артикул ДМС"]);
  const uA = s(d["Ед. Бух"]);
  const uB = s(d["Ед. ДМС"]);
  const pair = !!s(d["Код ДМС"]);
  const artOk = !!artA && artA.toLowerCase() === artB.toLowerCase();
  const unitOk = unitKey(uA) === unitKey(uB);
  const sim = Math.round(similarity(nameA, nameB) * 100);
  const go = (v: string, a: Answer = {}) => decide(v, a, c);
  useKeys({ "1": pair ? () => go("yes") : undefined, "2": () => setFind(true), "3": () => go("none"), "4": () => go("later") }, edit && !find);
  return (
    <>
      <IssueBanner item={item} />
      <div className="relative grid gap-3 lg:grid-cols-2">
        <Panel tag={base} tone="a">
          <div className="text-base font-medium leading-snug sm:text-lg"><DiffText text={nameA} other={nameB} /></div>
          <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-2 xl:grid-cols-4">
            <Field label={t("Kod")}><CopyCode code={s(d["Код Бух"])} /></Field>
            <Field label={t("Artikul")} tone={pair ? (artOk ? "ok" : "bad") : undefined}>{artA || "—"}</Field>
            <Field label={t("Birlik")} tone={pair ? (unitOk ? "ok" : "bad") : undefined}>{uA || "—"}</Field>
            <Field label={t("Qoldiq")}><span className="font-mono">{fmtNum(n(d["Остаток Бух 01.11"]), 3)}</span></Field>
          </div>
        </Panel>
        <span className="absolute left-1/2 top-1/2 z-10 hidden size-9 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full border bg-background lg:grid"><Link2 className="size-4 text-muted-foreground" /></span>
        <Panel tag="ДМС" tone="b" className={cn(!pair && "border-dashed")}>
          {pair ? (
            <>
              <div className="text-base font-medium leading-snug sm:text-lg"><DiffText text={nameB} other={nameA} /></div>
              <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-2 xl:grid-cols-4">
                <Field label={t("Kod")}><CopyCode code={s(d["Код ДМС"])} /></Field>
                <Field label={t("Artikul")} tone={artOk ? "ok" : "bad"}>{artB || "—"}</Field>
                <Field label={t("Birlik")} tone={unitOk ? "ok" : "bad"}>{uB || "—"}</Field>
                <Field label={t("Brend")}>{item.brand || "—"}</Field>
              </div>
            </>
          ) : <div className="grid min-h-28 place-items-center text-sm text-muted-foreground">{t("DMS juftligi yo'q")}</div>}
        </Panel>
      </div>
      {pair && (
        <div className="flex flex-wrap gap-2">
          <Pill ok={sim >= 70}>{t("Nom o'xshashligi")}: {sim}%</Pill><InfoTip k="sim" className="-ml-1.5" />
          <Pill ok={artOk}>{t(artOk ? "Artikul bir xil" : "Artikul farq qiladi")}</Pill>
          <Pill ok={unitOk}>{t(unitOk ? "Birlik bir xil" : "Birlik farq qiladi")}</Pill>
        </div>
      )}
      {item.verdict === "code" && <p className="flex flex-wrap items-center gap-2 rounded-lg bg-muted px-3 py-2 text-sm"><ArrowRight className="size-4" /><CopyCode code={s(item.answer.code)} />{item.answer.name}</p>}
      <Comment value={c} onChange={setC} disabled={!edit} />
      {edit && (
        <Actions>
          {pair && <Act v="yes" kind="goods" k="1" tone="ok" icon={<Check />} onClick={() => go("yes")}>{t("Mos")}</Act>}
          <Act v="code" kind="goods" k="2" icon={<Search />} onClick={() => setFind(true)}>{t("Boshqa kod")}</Act>
          <Act v="none" kind="goods" k="3" icon={<X />} onClick={() => go("none")}>{t("DMS'da yo'q")}</Act>
          <Act v="later" kind="goods" k="4" tone="quiet" icon={<Clock />} onClick={() => go("later")}>{t("Keyinroq")}</Act>
          <Reopen item={item} decide={decide} />
        </Actions>
      )}
      <Lookup open={find} onOpenChange={setFind} kind="dms" title={t("To'g'ri DMS kodini toping")} initial={artA} onPick={(r) => go("code", { code: r.code, name: r.name })} />
    </>
  );
}

/* ------------------------------------------------------------------ 5-fayl: birlashtirilgan juftlik */
interface Side { art: string; unit: string; brand: string; stock: number | null; dms: string; dms_name: string }
function MergedCard({ item, decide, edit }: CardProps) {
  const t = useT();
  const lang = useLang();
  const [c, setC] = useState(item.comment);
  const d = item.data;
  const a = (d._a ?? {}) as Partial<Side>;
  const b = (d._b ?? {}) as Partial<Side>;
  const nameA = s(d["Дубль: наименование"]);
  const nameB = s(d["Основная: наименование"]);
  const sim = Math.round(similarity(nameA, nameB) * 100);
  const go = (v: string) => decide(v, {}, c);
  useKeys({ "1": () => go("split"), "2": () => go("same"), "3": () => go("unknown"), "4": () => go("later") }, edit);
  const hard = item.issue === "r_conf" || item.issue === "r_high";
  const side = (x: Partial<Side>, code: string, stock: ReactNode) => (
    <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3">
      <Field label={t("Kod")}><CopyCode code={code} /></Field>
      <Field label={t("Artikul")} tone={a.art && b.art ? (a.art === b.art ? "ok" : "bad") : undefined}>{x.art || "—"}</Field>
      <Field label={t("Birlik")} tone={a.unit && b.unit ? (unitKey(a.unit) === unitKey(b.unit) ? "ok" : "bad") : undefined}>{x.unit || "—"}</Field>
      {stock}
      <Field label={t("Brend")}>{x.brand || "—"}</Field>
      <div className="col-span-2 sm:col-span-3"><Field label={t("ДМС tovari")}>{x.dms ? <><CopyCode code={x.dms} /> <span className="text-muted-foreground">{x.dms_name}</span></> : "—"}</Field></div>
    </div>
  );
  return (
    <>
      <div className={cn("flex items-start gap-2.5 rounded-xl border px-3.5 py-3 text-sm", hard ? "border-destructive/40 bg-destructive/10" : "border-warning/40 bg-warning/10")}>
        <TriangleAlert className={cn("mt-0.5 size-4 shrink-0", hard ? "text-destructive" : "text-warning")} />
        <div className="min-w-0"><div className="font-semibold">{issueLabel(item.issue, lang)}</div><div className="mt-0.5 break-words">{t("Nega shubhali")}: {s(d["Почему подозрительно"])}</div>
          <div className="mt-0.5 text-xs text-muted-foreground">{t("Qachon birlashtirilgan")}: {s(d["Когда объединены"])}</div></div>
      </div>
      <div className="relative grid gap-3 lg:grid-cols-2">
        <Panel tag={t("Dubl (birlashtirilgan karta)")} tone="a">
          <div className="text-base font-medium leading-snug sm:text-lg"><DiffText text={nameA} other={nameB} /></div>
          {side(a, s(d["Дубль: код"]), <Field label={t("Ko'chgan qoldiq")}><span className="font-mono font-semibold">{fmtNum(n(d["Дубль: остаток"]), 3)}</span></Field>)}
        </Panel>
        <span className="absolute left-1/2 top-1/2 z-10 hidden size-9 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full border bg-background lg:grid"><ArrowRight className="size-4 text-muted-foreground" /></span>
        <Panel tag={t("Asosiy (qoldiq shu kartaga o'tgan)")} tone="b">
          <div className="text-base font-medium leading-snug sm:text-lg"><DiffText text={nameB} other={nameA} /></div>
          {side(b, s(d["→ Основная: код"]), <Field label={t("Qoldiq 01.11")}><span className="font-mono">{b.stock == null ? "—" : fmtNum(b.stock, 3)}</span></Field>)}
        </Panel>
      </div>
      <div className="flex flex-wrap gap-2">
        <Pill ok={sim >= 90}>{t("Nom o'xshashligi")}: {sim}%</Pill><InfoTip k="sim" className="-ml-1.5" />
        {a.art && b.art && <Pill ok={a.art === b.art}>{t(a.art === b.art ? "Artikul bir xil" : "Artikul farq qiladi")}</Pill>}
        {a.dms && b.dms && <Pill ok={a.dms === b.dms && a.dms_name === b.dms_name}>{t(a.dms === b.dms && a.dms_name === b.dms_name ? "ДМС tovari bir xil" : "ДМС tovari boshqa")}</Pill>}
      </div>
      <Comment value={c} onChange={setC} disabled={!edit} />
      {edit && (
        <Actions>
          <Act v="split" kind="merged" k="1" icon={<X />} onClick={() => go("split")} className="border-destructive/40 text-destructive">{t("Har xil — ajratish")}</Act>
          <Act v="same" kind="merged" k="2" icon={<Check />} onClick={() => go("same")} className="border-success/40 text-success">{t("Dubl — to'g'ri")}</Act>
          <Act v="unknown" kind="merged" k="3" icon={<Search />} onClick={() => go("unknown")}>{t("Bilmayman")}</Act>
          <Act v="later" kind="merged" k="4" tone="quiet" icon={<Clock />} onClick={() => go("later")}>{t("Keyinroq")}</Act>
          <Reopen item={item} decide={decide} />
        </Actions>
      )}
    </>
  );
}

function DmsCard({ item, decide, edit }: CardProps) {
  const t = useT();
  const [c, setC] = useState(item.comment);
  const [find, setFind] = useState(false);
  const d = item.data;
  const go = (v: string, a: Answer = {}) => decide(v, a, c);
  useKeys({ "1": () => setFind(true), "2": () => go("create"), "3": () => go("skip"), "4": () => go("later") }, edit && !find);
  return (
    <>
      <Panel tag={`ДМС ${s(d["База ДМС"])}`} tone="b">
        <div className="text-base font-medium leading-snug sm:text-lg">{item.title}</div>
        <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
          <Field label={t("Kod")}><CopyCode code={s(d["Код ДМС"])} /></Field>
          <Field label={t("Artikul")}>{s(d["Артикул бух. ДМС"]) || "—"}</Field>
          <Field label="PLU">{s(d["PLU"]) || "—"}</Field>
          <Field label={t("Birlik")}>{s(d["Ед. ДМС"]) || "—"}</Field>
          <Field label={t("Qoldiq")}><span className="font-mono">{fmtNum(n(d["Остаток ДМС 01.11"]), 3)}</span></Field>
          <Field label="Бух">{s(d["Бух по складу"]) || "—"}</Field>
        </div>
      </Panel>
      {item.verdict === "code" && <p className="flex flex-wrap items-center gap-2 rounded-lg bg-muted px-3 py-2 text-sm"><ArrowRight className="size-4" /><CopyCode code={s(item.answer.code)} />{item.answer.name}</p>}
      <Comment value={c} onChange={setC} disabled={!edit} />
      {edit && (
        <Actions>
          <Act v="code" kind="dms" k="1" tone="ok" icon={<Search />} onClick={() => setFind(true)}>{t("Бух kodi")}</Act>
          <Act v="create" kind="dms" k="2" icon={<Plus />} onClick={() => go("create")}>{t("Бух'da yaratish")}</Act>
          <Act v="skip" kind="dms" k="3" icon={<X />} onClick={() => go("skip")}>{t("Бух'da kerak emas")}</Act>
          <Act v="later" kind="dms" k="4" tone="quiet" icon={<Clock />} onClick={() => go("later")}>{t("Keyinroq")}</Act>
          <Reopen item={item} decide={decide} />
        </Actions>
      )}
      <Lookup open={find} onOpenChange={setFind} kind="star,supp" title={t("Бух tovarini toping")} initial={s(d["Артикул бух. ДМС"])} onPick={(r) => go("code", { code: r.code, name: r.name, base: r.kind })} />
    </>
  );
}

/* ------------------------------------------------------------------ dubl guruhi */
function DupGroup({ item, decide, edit }: CardProps) {
  const t = useT();
  const cards = item.data.cards as DupCard[];
  const a = item.answer;
  const bux = item.section !== "dup_food" && item.section !== "dup_nonfood";
  const star = item.section.endsWith("_star");
  const [main, setMain] = useState(a.main ?? cards.find((x) => x.suggest)?.code ?? "");
  const [out, setOut] = useState<string[]>(a.out ?? []);
  const [added, setAdded] = useState<string[]>(a.added ?? []);
  const [names, setNames] = useState<Record<string, string>>(a.names ?? {});
  const [coef, setCoef] = useState<Record<string, string>>(() => Object.fromEntries(Object.entries((a.coef as Record<string, number>) ?? {}).map(([k, v]) => [k, String(v)])));
  const [c, setC] = useState(item.comment);
  const [find, setFind] = useState(false);
  const mainCard = cards.find((x) => x.code === main);
  const keep = cards.filter((x) => !out.includes(x.code));
  const total = keep.reduce((sum, x) => {
    const differs = x.code !== main && mainCard?.unit && x.unit && unitKey(x.unit) !== unitKey(mainCard.unit);
    return sum + x.stock * (differs ? Number(coef[x.code]?.replace(",", ".")) || 0 : 1);
  }, 0);
  const valid = !!main && keep.length + added.length > 1;
  const merge = () => decide("merge", { main, out, added, names, coef: Object.fromEntries(Object.entries(coef).filter(([, v]) => v).map(([k, v]) => [k, Number(v.replace(",", "."))])) }, c);
  useKeys({ "1": valid ? merge : undefined, "2": () => decide("notdup", {}, c), "4": () => decide("later", {}, c) }, edit && !find);
  const names0 = mainCard?.name ?? "";
  return (
    <>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
        <span className="rounded-md bg-violet/12 px-2 py-1 text-violet"><span className="text-xs">{bux ? "Товар ДМС" : "Артикул бух."}</span> <CopyCode code={s(item.data.ref)} /></span>
        <span className="text-base font-medium">{s(item.data.ref_name)}</span>
        <Badge variant="secondary">{t("{n} ta bir xil karta", { n: cards.length })}</Badge>
        <IssueChip item={item} />
        {item.data.src === 2 && <Badge variant="outline">{t("4-faylda yo'q takror")}</Badge>}
      </div>
      <RiskNote item={item} />
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {cards.map((x) => {
          const isMain = x.code === main;
          const isOut = out.includes(x.code);
          const differs = !!mainCard && !isMain && !isOut && !!x.unit && !!mainCard.unit && unitKey(x.unit) !== unitKey(mainCard.unit);
          return (
            <div key={x.code} className={cn("flex flex-col rounded-xl border bg-card p-4 transition-all", isMain && "border-primary ring-2 ring-primary/25", isOut && "border-dashed opacity-60")}>
              <div className="mb-2 flex flex-wrap items-center gap-1.5">
                {isMain ? <><Badge className="gap-1"><Star className="size-3" />{t("Asosiy")}</Badge><InfoTip k="main" /></>
                  : <Badge variant="outline" className="text-muted-foreground">{t(isOut ? "Guruhdan chiqarilgan" : "Nofaol bo'ladi")}</Badge>}
                {x.suggest && <Badge variant="outline" className="border-success/40 text-success">{t("Taklif")}</Badge>}
                {x.suggest && <InfoTip k="suggest" />}
              </div>
              <div className="text-sm font-medium leading-snug">{isMain || !names0 ? x.name : <DiffText text={x.name} other={names0} />}</div>
              <div className="mt-3 grid grid-cols-2 gap-2.5">
                <Field label={t("Kod")}><CopyCode code={x.code} /></Field>
                <Field label={t("Qoldiq")}><span className="font-mono">{fmtNum(x.stock, 3)}</span></Field>
                {bux ? <Field label={t("Birlik")} tone={differs ? "bad" : undefined}>{x.unit || "—"}</Field> : <Field label="PLU">{x.plu || "—"}</Field>}
                {bux && <Field label={t("Artikul")} tone={x.art && x.dms_art && x.art !== x.dms_art ? "bad" : undefined}>{x.art || "—"}</Field>}
                {bux && <Field label={t("Oxirgi harakat")}>{x.moved || "—"}</Field>}
                <Field label={t("Brend")}>{x.brand || "—"}</Field>
                {!isMain && names0 && <Field label={t("Asosiyga o'xshashligi")} tone={similarity(x.name, names0) >= 0.95 ? "ok" : similarity(x.name, names0) < 0.6 ? "bad" : undefined}><span className="font-mono">{Math.round(similarity(x.name, names0) * 100)}%</span></Field>}
              </div>
              {differs && edit && (
                <label className="mt-3 block text-xs text-muted-foreground">{t("Koeffitsient: 1 {a} = ? {b}", { a: x.unit, b: mainCard!.unit })}<InfoTip k="coef" className="ml-1" />
                  <Input inputMode="decimal" value={coef[x.code] ?? ""} onChange={(e) => setCoef({ ...coef, [x.code]: e.target.value })} className="mt-1 h-10 font-mono text-base text-foreground sm:text-sm" />
                </label>
              )}
              {edit && (
                <div className="mt-auto flex gap-2 pt-3">
                  {!isMain && <Button type="button" variant="outline" className="h-10 flex-1 sm:h-8" onClick={() => { setMain(x.code); setOut(out.filter((y) => y !== x.code)); }}>{t("Asosiy qilish")}</Button>}
                  {!isMain && <Button type="button" variant="ghost" className="h-10 sm:h-8" onClick={() => setOut(isOut ? out.filter((y) => y !== x.code) : [...out, x.code])}>{t(isOut ? "Guruhga qaytarish" : "Guruhdan chiqarish")}</Button>}
                  {!isMain && <InfoTip k="out" className="self-center" side="top" />}
                </div>
              )}
            </div>
          );
        })}
        {added.map((code) => (
          <div key={code} className="flex flex-col rounded-xl border border-primary/40 bg-primary/5 p-4">
            <Badge variant="outline" className="w-fit">{t("Qo'shilgan")}</Badge>
            <div className="mt-2 text-sm">{names[code]}</div><CopyCode code={code} />
            {edit && <Button type="button" variant="ghost" className="mt-auto h-9" onClick={() => setAdded(added.filter((y) => y !== code))}><X />{t("Guruhdan chiqarish")}</Button>}
          </div>
        ))}
        {edit && (
          <button type="button" onClick={() => setFind(true)} className="grid min-h-24 place-items-center rounded-xl border border-dashed text-sm text-muted-foreground transition-colors hover:border-primary/50 hover:text-foreground">
            <span className="grid justify-items-center gap-1 px-4 text-center"><span className="flex items-center gap-2"><Plus className="size-4" />{t("Karta qo'shish")}</span><AddHint /></span>
          </button>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-x-5 gap-y-1 rounded-lg bg-muted px-4 py-3 text-sm">
        <span className="inline-flex items-center font-medium">{t("Natija")}<InfoTip k="result" side="top" /></span>
        {main ? <span className="font-mono">{main}</span> : <span className="text-warning">{t("Asosiy kartani tanlang")}</span>}
        <span className="text-muted-foreground">{t("Yakuniy qoldiq")}: <b className="font-mono text-foreground">{fmtNum(total, 3)}</b></span>
        <span className="text-muted-foreground">{t("{n} ta karta nofaol bo'ladi", { n: Math.max(0, keep.length + added.length - (main ? 1 : 0)) })}</span>
      </div>
      <Comment value={c} onChange={setC} disabled={!edit} />
      {edit && (
        <Actions>
          <Act v="merge" kind="dup" why={t("Avval asosiy kartani tanlang")} k="1" tone="ok" icon={<Check />} disabled={!valid} onClick={merge}>{t("Birlashtirish")}</Act>
          <Act v="notdup" kind="dup" k="2" icon={<X />} onClick={() => decide("notdup", {}, c)}>{t("Dubl emas")}</Act>
          <Act v="later" kind="dup" k="4" tone="quiet" icon={<Clock />} onClick={() => decide("later", {}, c)}>{t("Keyinroq")}</Act>
          <Reopen item={item} decide={decide} />
        </Actions>
      )}
      <Lookup open={find} onOpenChange={setFind} kind={!bux ? "dms" : star ? "star" : "supp"} base={item.section === "dup_food" ? "food" : item.section === "dup_nonfood" ? "nonfood" : ""} title={t("Karta qo'shish")}
        onPick={(r) => { if (!cards.some((x) => x.code === r.code) && !added.includes(r.code)) { setAdded([...added, r.code]); setNames({ ...names, [r.code]: r.name }); } }} />
    </>
  );
}
export interface Risk { codes: string[]; risk: string; why: string }
function RiskNote({ item }: { item: Item }) {
  const t = useT();
  const lang = useLang();
  const risk = (item.data.risk ?? []) as Risk[];
  if (!risk.length) return null;
  return (
    <div role="note" className="rounded-xl border border-destructive/40 bg-destructive/10 px-3.5 py-3 text-sm">
      <div className="flex items-center gap-2 font-semibold"><TriangleAlert className="size-4 shrink-0 text-destructive" />{t("5-fayl ogohlantirishi: bu kartalar har xil tovar bo'lishi mumkin")}</div>
      <ul className="mt-1 grid gap-0.5">{risk.map((r) => <li key={r.codes.join()} className="break-words"><span className="font-mono text-xs">{r.codes.join(" → ")}</span> · {issueLabel(r.risk, lang)} · {r.why}</li>)}</ul>
    </div>
  );
}
function AddHint() {
  const tip = useTip();
  return <span className="text-[11px] leading-snug">{tip("add")}</span>;
}
function IssueChip({ item }: { item: Item }) {
  const lang = useLang();
  return item.issue ? <Badge variant="outline" className={cn("border-transparent", item.issue === "same" ? "bg-success/12 text-success" : "bg-warning/15 text-warning")}>{issueLabel(item.issue, lang)}</Badge> : null;
}

/* ------------------------------------------------------------------ birliklar */
function UnitCard({ item, decide, edit }: CardProps) {
  const t = useT();
  const nx = item.section === "units_nx";
  const d = item.data;
  const a = nx ? s(d["Ед. ДМС"]) : s(d["Ед. Бух"]);
  const b = nx ? s(d["Ед. Бух"]) : s(d["Ед. ДМС"]);
  const sug = nx ? "" : s(d["Предлагаем: ед. ДМС в 1 ед. Бух"]);
  const [v, setV] = useState(item.answer.coef ? String(item.answer.coef) : sug);
  const [c, setC] = useState(item.comment);
  const num = Number(v.replace(",", "."));
  const save = () => decide("coef", { coef: num }, c);
  useKeys({ "1": num > 0 ? save : undefined, "2": nx ? () => decide("stock", {}, c) : undefined, "4": () => decide("later", {}, c) }, edit);
  return (
    <>
      {nx && <IssueBanner item={item} />}
      <Card className="gap-5 p-5">
        {nx && <div className="text-base font-medium">{item.title}</div>}
        <div className="flex flex-wrap items-center justify-center gap-3 py-2 text-lg sm:text-2xl">
          <span className="rounded-lg bg-primary/12 px-3 py-1.5 font-medium text-primary">1 {a || "—"}</span><span>=</span>
          <Input aria-label={t("1 {a} ichida nechta {b}?", { a, b })} inputMode="decimal" disabled={!edit} value={v} onChange={(e) => setV(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && num > 0) save(); }} className="h-14 w-32 text-center font-mono text-2xl" />
          <span className="rounded-lg bg-violet/12 px-3 py-1.5 font-medium text-violet">{b || "—"}</span>
        </div>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {nx ? (
            <>
              <Field label={t("Kod")}><CopyCode code={s(d["Код Бух"])} /></Field><Field label={t("Artikul")}>{s(d["Артикул"]) || "—"}</Field>
              <Field label={`${t("Qoldiq")} Бух ${s(d["Бух"])}`}><span className="font-mono">{fmtNum(n(d["Остаток Бух 01.11"]), 3)}</span></Field>
              <Field label={`${t("Qoldiq")} ДМС`}><span className="font-mono">{fmtNum(n(d["Остаток ДМС 01.11"]), 3)}</span></Field>
              <Field label={t("Farq")}><span className="font-mono">× {fmtNum(n(d["_q"]), 3)}</span></Field>
            </>
          ) : (
            <>
              <Field label={t("Tovarlar soni")}><span className="font-mono">{fmtNum(n(d["Товаров"]))}</span></Field>
              <div className="col-span-2 sm:col-span-3"><Field label={t("Misol")}>{s(d["Пример товара"])}</Field></div>
              {sug && <Field label={t("Taklif")}><button type="button" disabled={!edit} onClick={() => setV(sug)} className="font-mono text-primary underline-offset-4 hover:underline">{sug}</button></Field>}
            </>
          )}
        </div>
      </Card>
      <Comment value={c} onChange={setC} disabled={!edit} />
      {edit && (
        <Actions>
          <Act v="coef" kind={nx ? "nx" : "units"} why={t("Avval sonni kiriting")} k="1" tone="ok" icon={<Check />} disabled={!(num > 0)} onClick={save}>{t("Saqlash")}</Act>
          {nx && <Act v="stock" kind={nx ? "nx" : "units"} k="2" icon={<TriangleAlert />} onClick={() => decide("stock", {}, c)}>{t("Qoldiq xatosi")}</Act>}
          <Act v="later" kind={nx ? "nx" : "units"} k="4" tone="quiet" icon={<Clock />} onClick={() => decide("later", {}, c)}>{t("Keyinroq")}</Act>
          <Reopen item={item} decide={decide} />
        </Actions>
      )}
    </>
  );
}

/* ------------------------------------------------------------------ omborlar */
function WhCard({ item, decide, edit }: CardProps) {
  const t = useT();
  const d = item.data;
  const star = s(d["Сейчас в Бух STAR: склад (подразделение)"]);
  const supp = s(d["Сейчас в Бух SUPP: склад (подразделение)"]);
  const [dest, setDest] = useState(item.answer.dest ?? (star && !supp ? "STAR" : supp && !star ? "SUPP" : ""));
  const [wh, setWh] = useState(item.answer.wh ?? "");
  const [dep, setDep] = useState(item.answer.dep ?? "");
  const [c, setC] = useState(item.comment);
  const [find, setFind] = useState<"" | "wh" | "dep">("");
  const cur = dest === "STAR" ? star : dest === "SUPP" ? supp : "";
  const ok = !!dest && (dest === "никуда" || !!cur || !!wh);
  const save = () => decide("dest", { dest, wh, dep }, c);
  useKeys({ "1": ok ? save : undefined, "4": () => decide("later", {}, c) }, edit && !find);
  const pick = (k: "wh" | "dep", v: string, set: (x: string) => void, label: string) => (
    <div className="min-w-0">
      <div className="mb-1 flex items-center text-[11px] text-muted-foreground">{label}<InfoTip k="whs" /></div>
      <div className="flex gap-1.5">
        <Button type="button" variant="outline" disabled={!edit} className="h-11 min-w-0 flex-1 justify-start" onClick={() => setFind(k)}><Search /><span className="truncate">{v || (cur ? t("Hozirgidek qolsin") : t("Tanlash"))}</span></Button>
        {v && edit && <Button type="button" variant="ghost" size="icon" className="size-11" onClick={() => set("")} aria-label={t("Tozalash")}><X /></Button>}
      </div>
    </div>
  );
  return (
    <>
      <IssueBanner item={item} />
      <Panel tag={`ДМС ${s(d["База ДМС"])}`} tone="b">
        <div className="text-base font-medium sm:text-lg">{item.title}</div>
        <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
          <Field label={t("Kod")}><CopyCode code={s(d["Код склада ДМС"])} /></Field><Field label="ИНН">{s(d["ИНН склада"]) || "—"}</Field>
          <Field label={t("Qoldiq")}><span className="font-mono">{fmtNum(n(d["Остаток 01.11, шт."]))}</span></Field><Field label="Организация">{s(d["Организация ДМС"])}</Field>
        </div>
      </Panel>
      <Card className="gap-4 p-4 sm:p-5">
        <div>
          <div className="mb-2 flex items-center text-sm font-medium">{t("Qayerga ketadi")}<InfoTip k="dest" /></div>
          <div className="grid gap-2 sm:grid-cols-3">
            {([["STAR", star], ["SUPP", supp], ["никуда", ""]] as const).map(([k, now]) => (
              <button key={k} type="button" disabled={!edit} onClick={() => { setDest(k); setWh(""); setDep(""); }}
                className={cn("min-h-16 rounded-xl border p-3 text-left transition-all", dest === k ? "border-primary bg-primary/8 ring-2 ring-primary/20" : "hover:border-primary/40")}>
                <div className="font-medium">{k}</div>{k !== "никуда" && <div className="mt-0.5 text-xs text-muted-foreground">{t("Hozir")}: {now || "—"}</div>}
              </button>
            ))}
          </div>
        </div>
        {dest && dest !== "никуда" && <div className="grid gap-3 sm:grid-cols-2">{pick("wh", wh, setWh, t("Бух ombori"))}{pick("dep", dep, setDep, t("Бух bo'linmasi"))}</div>}
      </Card>
      <Comment value={c} onChange={setC} disabled={!edit} />
      {edit && (
        <Actions>
          <Act v="dest" kind="wh" why={t("Avval bazani tanlang")} k="1" tone="ok" icon={<Check />} disabled={!ok} onClick={save}>{t("Saqlash")}</Act>
          <Act v="later" kind="wh" k="4" tone="quiet" icon={<Clock />} onClick={() => decide("later", {}, c)}>{t("Keyinroq")}</Act>
          <Reopen item={item} decide={decide} />
        </Actions>
      )}
      <Lookup open={!!find} onOpenChange={(v) => { if (!v) setFind(""); }} kind={`${find || "wh"}_${dest.toLowerCase()}`} title={t(find === "dep" ? "Бух bo'linmasi" : "Бух ombori")}
        onPick={(r) => (find === "dep" ? setDep(r.name) : setWh(r.name))} />
    </>
  );
}

/* ------------------------------------------------------------------ to'liq ma'lumot va tarix */
function describe(h: { verdict?: string; answer?: Answer; status?: string; comment?: string } | undefined, t: T): string {
  if (!h) return "";
  const a = h.answer ?? {};
  const extra = [a.code, a.main, a.dest && [a.dest, a.wh, a.dep].filter(Boolean).join(" / "), typeof a.coef === "number" ? a.coef : "", a.out?.length ? `−${a.out.length}` : "", a.added?.length ? `+${a.added.length}` : ""].filter(Boolean).join(" ");
  return [h.status === "done" && h.verdict ? t(verdictKey(h.verdict)) : h.status ? t(STATUS[h.status as keyof typeof STATUS]) : "", extra, h.comment].filter(Boolean).join(" · ");
}
export { describe };

export function Extra({ item, open }: { item: Item; open: (section: Item["section"], id: number) => void }) {
  const t = useT();
  const q = useQuery({ queryKey: ["nsi", "item", item.id], queryFn: () => nsi.item(item.id), staleTime: 15_000 });
  const d: Detail | undefined = q.data;
  const rows = Object.entries(item.data).filter(([k, v]) => k !== "cards" && !k.startsWith("_") && v !== null && v !== "" && !["group", "ref", "ref_name"].includes(k));
  return (
    <div className="mt-5 grid gap-4 lg:grid-cols-2">
      {!!d?.related.length && (
        <div className="flex flex-wrap gap-2 lg:col-span-2">
          {d.related.map((r) => (
            <button key={r.type} type="button" onClick={() => open(r.section, r.id)} className="inline-flex items-center gap-2 rounded-lg border bg-card px-3 py-2 text-sm hover:border-primary/40">
              <Link2 className="size-4 text-primary" />{t(r.type === "dup" ? "Dubl guruhida" : r.type === "merged" ? "Birlashtirilganlar bo'limida" : "Qoldiq N marta farq")}<span className="text-muted-foreground">{r.type === "nx" ? `× ${r.title}` : r.n}</span><StatusBadge item={{ status: r.status, verdict: "" }} t={t} />
            </button>
          ))}
        </div>
      )}
      {rows.length > 0 && (
        <details className="rounded-xl border bg-card">
          <summary className="cursor-pointer px-4 py-3 text-sm font-medium">{t("Barcha ma'lumotlar")}</summary>
          <dl className="grid gap-x-4 px-4 pb-4 text-sm sm:grid-cols-2">
            {rows.map(([k, v]) => <div key={k} className="min-w-0 border-t py-2"><dt className="text-[11px] text-muted-foreground">{k}</dt><dd className="break-words">{s(v)}</dd></div>)}
          </dl>
        </details>
      )}
      <details className="rounded-xl border bg-card">
        <summary className="cursor-pointer px-4 py-3 text-sm font-medium">{t("O'zgarishlar tarixi")} <span className="text-muted-foreground">{d?.history.length ?? ""}</span></summary>
        <ol className="px-4 pb-3 text-sm">
          {d?.history.length === 0 && <li className="py-2 text-muted-foreground">{t("Yozuvlar yo'q")}</li>}
          {d?.history.map((h) => (
            <li key={h.id} className="border-t py-2">
              <div className="flex flex-wrap gap-x-2 text-xs text-muted-foreground"><span>{fmtDT(h.at)}</span><span className="text-foreground">{h.by || "—"}</span><span>{t(ACTIONS[h.action] ?? h.action)}</span></div>
              <div className="mt-0.5 break-words"><span className="text-muted-foreground line-through">{describe(h.before, t)}</span> → {describe(h.after, t)}</div>
            </li>
          ))}
        </ol>
      </details>
    </div>
  );
}

export function ItemCard(p: CardProps) {
  if (p.item.data.cards) return <DupGroup {...p} />;
  if (p.item.section.startsWith("merged_")) return <MergedCard {...p} />;
  if (p.item.section === "goods_dms") return <DmsCard {...p} />;
  if (p.item.section.startsWith("goods_")) return <GoodsCard {...p} />;
  if (p.item.section === "wh") return <WhCard {...p} />;
  return <UnitCard {...p} />;
}
