"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarClock, CheckCheck, Copy, Download, FileSpreadsheet, Gauge, KeyRound, ListTodo, Plus, RotateCcw, Trash2, TriangleAlert, Upload } from "lucide-react";
import { useRef, useState } from "react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { toast } from "sonner";

import { CHART, ChartCard, axisProps, tooltipStyle } from "@/components/charts/chart-kit";
import { EmptyState, ErrorState, PageHeader, StatCard } from "@/components/common/page";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { errorMessage } from "@/lib/api/client";
import { fmtDT, fmtNum } from "@/lib/format";

import { nsi, type AccessRow, type Boot, type ImportReport, type Level, type Section } from "./api";
import { describe } from "./cards";
import { InfoTip, useTip } from "./help";
import { ACTIONS, GROUPS, LEVELS, SEC, groupOfSection, issueLabel, useLang, useT } from "./i18n";

const selectCls = "h-11 rounded-lg border bg-background px-2.5 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring/40 sm:h-9";
const KINDS: Record<string, string> = { wh: "1. Соответствие складов", goods: "2. Соответствие товаров", units: "3. Единицы измерения", dups: "4. Дубли", merged: "5. Возможно разные товары объединены" };
const label = (s: Section, t: (x: string) => string) => `${t(groupOfSection(s))} · ${SEC[s]}`;

function Bars({ done, total }: { done: number; total: number }) {
  return <div className="h-1.5 overflow-hidden rounded-full bg-muted"><div className="h-full rounded-full bg-success transition-[width]" style={{ width: `${total ? (done / total) * 100 : 0}%` }} /></div>;
}

/* ------------------------------------------------------------------ analitika */
export function StatsView({ boot, open }: { boot: Boot; open: (s: Section) => void }) {
  const t = useT();
  const lang = useLang();
  const tip = useTip();
  const [sec, setSec] = useState("");
  const q = useQuery({ queryKey: ["nsi", "stats", sec], queryFn: () => nsi.stats(sec), staleTime: 15_000 });
  if (q.isError) return <ErrorState title={t("Yuklanmadi")} hint={errorMessage(q.error)} onRetry={() => void q.refetch()} retryLabel={t("Qayta urinish")} />;
  if (!q.data) return <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">{[1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-28" />)}</div>;
  const d = q.data;
  const keys = Object.keys(d.counts) as Section[];
  const total = keys.reduce((a, k) => a + d.counts[k].total, 0);
  const done = keys.reduce((a, k) => a + d.counts[k].done, 0);
  const need = keys.reduce((a, k) => a + d.counts[k].need, 0);
  return (
    <>
      <PageHeader title={t("Analitika")} actions={
        <select aria-label={t("Barcha bo'limlar")} className={selectCls} value={sec} onChange={(e) => setSec(e.target.value)}>
          <option value="">{t("Barcha bo'limlar")}</option>{boot.me.sections.map((s) => <option key={s} value={s}>{label(s, t)}</option>)}
        </select>} />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard icon={CheckCheck} label={t("Bajarildi")} value={`${fmtNum(done)} / ${fmtNum(total)}`} progress={total ? done / total : 0} tone="success" />
        <StatCard icon={ListTodo} label={t("Qo'lda ko'rish shart")} value={need} tone={need ? "warning" : "success"} hint={tip("need")} />
        <StatCard icon={Gauge} label={t("Kunlik sur'at")} value={fmtNum(d.speed, 1)} hint={tip("speed")} />
        <StatCard icon={CalendarClock} label={t("Tugash prognozi")} value={d.left === 0 ? "✓" : d.forecast_days ? t("{n} kun", { n: d.forecast_days }) : "—"} hint={`${t("{n} qoldi", { n: fmtNum(d.left) })}. ${tip("forecast")}`} />
      </div>
      <ChartCard title={t("30 kunlik qarorlar")} className="mt-4">
        <div className="h-52"><ResponsiveContainer width="100%" height="100%">
          <BarChart data={d.daily.map((x) => ({ ...x, d: `${x.d.slice(8, 10)}.${x.d.slice(5, 7)}` }))} margin={{ left: -18, right: 4, top: 4 }}>
            <XAxis dataKey="d" {...axisProps} interval="preserveStartEnd" minTickGap={24} /><YAxis {...axisProps} allowDecimals={false} />
            <Tooltip {...tooltipStyle} /><Bar dataKey="n" name={t("Qarorlar")} fill={CHART.primary} radius={[4, 4, 0, 0]} />
          </BarChart></ResponsiveContainer></div>
      </ChartCard>
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card className="gap-3 p-5">
          <h3 className="text-sm font-semibold">{t("Bo'limlar holati")}</h3>
          {keys.map((k) => (
            <button key={k} type="button" onClick={() => open(k)} className="group grid gap-1.5 text-left">
              <span className="flex justify-between gap-2 text-sm"><span className="truncate group-hover:text-primary">{label(k, t)}</span><span className="shrink-0 font-mono text-xs text-muted-foreground">{fmtNum(d.counts[k].done)} / {fmtNum(d.counts[k].total)}</span></span>
              <Bars done={d.counts[k].done} total={d.counts[k].total} />
            </button>
          ))}
        </Card>
        <Card className="gap-3 p-5">
          <h3 className="text-sm font-semibold">{t("Muammo turlari")}</h3>
          {d.issues.slice(0, 14).map((x) => (
            <div key={x.section + x.issue} className="grid gap-1.5">
              <span className="flex justify-between gap-2 text-sm"><span className="truncate">{issueLabel(x.issue, lang)} <span className="text-xs text-muted-foreground">{label(x.section, t)}</span></span><span className="shrink-0 font-mono text-xs text-muted-foreground">{fmtNum(x.done)} / {fmtNum(x.n)}</span></span>
              <Bars done={x.done} total={x.n} />
            </div>
          ))}
        </Card>
      </div>
      <Card className="mt-4 gap-3 p-0">
        <h3 className="px-5 pt-5 text-sm font-semibold">{t("Xodimlar")}</h3>
        <div className="overflow-x-auto"><table className="w-full min-w-[720px] text-sm">
          <thead><tr className="border-b text-left text-xs text-muted-foreground">{["Xodim", "Qarorlar", "Bajarildi", "Birma-bir", "Bugun", "7 kun", "Kuniga", "Qaytarilgan", "Oxirgi faollik"].map((h, i) => <th key={h} className={i && i < 8 ? "px-3 py-2 text-right font-medium" : "px-5 py-2 font-medium"}>{t(h)}</th>)}</tr></thead>
          <tbody>{d.people.map((p) => (
            <tr key={p.id} className="border-b last:border-0">
              <td className="px-5 py-2.5"><div className="font-medium">{p.name}</div><div className="max-w-72 truncate text-xs text-muted-foreground">{p.level && t(LEVELS[p.level])} · {p.sections.length === boot.me.sections.length ? t("Barcha bo'limlar") : p.sections.map((s) => label(s, t)).join(", ")}</div></td>
              {[p.decisions, p.done, p.single, p.today, p.week, p.per_day, p.undone].map((v, i) => <td key={i} className="px-3 py-2.5 text-right font-mono">{fmtNum(v, 1)}</td>)}
              <td className="px-5 py-2.5 text-xs text-muted-foreground">{fmtDT(p.last)}</td>
            </tr>))}</tbody>
        </table></div>
        {d.people.length === 0 && <p className="px-5 pb-5 text-sm text-muted-foreground">{t("Yozuvlar yo'q")}</p>}
      </Card>
    </>
  );
}

/* ------------------------------------------------------------------ tarix */
export function HistoryView({ boot, open }: { boot: Boot; open: (s: Section, id: number) => void }) {
  const t = useT();
  const qc = useQueryClient();
  const [p, setP] = useState({ section: "", action: "", user: "", q: "", page: 1 });
  const q = useQuery({ queryKey: ["nsi", "history", p], queryFn: () => nsi.history(Object.fromEntries(Object.entries(p).filter(([, v]) => v))), placeholderData: (o) => o });
  const stats = useQuery({ queryKey: ["nsi", "stats", ""], queryFn: () => nsi.stats(), staleTime: 60_000 });
  const set = (x: Partial<typeof p>) => setP({ ...p, page: 1, ...x });
  const undo = async (id: number) => {
    try {
      await nsi.undo({ history: id });
      toast.success(t("Qaytarildi"));
      void qc.invalidateQueries({ queryKey: ["nsi"] });
    } catch (e) {
      toast.error(errorMessage(e));
    }
  };
  const pages = q.data ? Math.max(1, Math.ceil(q.data.count / q.data.size)) : 1;
  return (
    <>
      <PageHeader title={t("Tarix")} />
      <div className="mb-3 flex flex-wrap gap-2">
        <Input value={p.q} onChange={(e) => set({ q: e.target.value })} placeholder={t("Qidirish: kod, nom, artikul")} className="h-11 w-full text-base sm:h-9 sm:w-64 sm:text-sm" />
        <select aria-label={t("Barcha bo'limlar")} className={selectCls} value={p.section} onChange={(e) => set({ section: e.target.value })}><option value="">{t("Barcha bo'limlar")}</option>{boot.me.sections.map((s) => <option key={s} value={s}>{label(s, t)}</option>)}</select>
        <select aria-label={t("Barcha xodimlar")} className={selectCls} value={p.user} onChange={(e) => set({ user: e.target.value })}><option value="">{t("Barcha xodimlar")}</option>{stats.data?.people.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select>
        <select aria-label={t("Barcha amallar")} className={selectCls} value={p.action} onChange={(e) => set({ action: e.target.value })}><option value="">{t("Barcha amallar")}</option>{Object.entries(ACTIONS).map(([k, v]) => <option key={k} value={k}>{t(v)}</option>)}</select>
      </div>
      {q.data?.results.length === 0 ? <EmptyState title={t("Yozuvlar yo'q")} /> : (
        <div className="overflow-hidden rounded-xl border bg-card">
          {q.data?.results.map((h) => (
            <div key={h.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 border-b px-4 py-3 last:border-0">
              <div className="w-full shrink-0 text-xs text-muted-foreground sm:w-40"><span className="text-foreground">{h.by || "—"}</span><br className="hidden sm:block" /> <span>{fmtDT(h.at)}</span></div>
              <button type="button" className="min-w-0 flex-1 basis-60 text-left" onClick={() => h.item && open(h.section, h.item.id)}>
                <div className="truncate text-sm font-medium hover:text-primary">{h.item?.title}</div>
                <div className="truncate text-xs text-muted-foreground">{label(h.section, t)}</div>
              </button>
              <div className="min-w-0 basis-56 text-sm"><span className="text-muted-foreground line-through">{describe(h.before, t)}</span> → {describe(h.after, t)}</div>
              <Badge variant="outline">{t(ACTIONS[h.action] ?? h.action)}</Badge>
              {h.undone ? <span className="text-xs text-muted-foreground">{t("Qaytarilgan yozuv")}</span>
                : (h.action === "decide" || h.action === "bulk") && boot.me.edit.includes(h.section) && (h.uid === boot.me.id || boot.me.level === "manager")
                  ? <Button type="button" variant="ghost" className="h-10 sm:h-8" onClick={() => void undo(h.id)}><RotateCcw />{t("Bekor qilish")}</Button> : null}
              {!h.undone && (h.action === "decide" || h.action === "bulk") && <InfoTip k="undo" side="left" />}
            </div>
          ))}
        </div>
      )}
      {pages > 1 && (
        <div className="mt-3 flex items-center justify-center gap-3 text-sm">
          <Button variant="outline" className="h-10" disabled={p.page <= 1} onClick={() => setP({ ...p, page: p.page - 1 })}>{t("Oldingi")}</Button><span className="font-mono text-xs">{p.page} / {pages}</span>
          <Button variant="outline" className="h-10" disabled={p.page >= pages} onClick={() => setP({ ...p, page: p.page + 1 })}>{t("Keyingi")}</Button>
        </div>
      )}
    </>
  );
}

/* ------------------------------------------------------------------ import / eksport */
const SECTION_FILE: Record<string, Section[]> = { wh: ["wh"], goods: ["goods_star", "goods_supp", "goods_dms"], units: ["units_pairs", "units_nx"], dups: ["dup_star", "dup_supp", "dup_food", "dup_nonfood"], merged: ["merged_star", "merged_supp"] };
export function ExchangeView({ boot }: { boot: Boot }) {
  const t = useT();
  const qc = useQueryClient();
  const tip = useTip();
  const manager = boot.me.level === "manager";
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState("");
  const [rep, setRep] = useState<ImportReport | null>(null);
  const b = useQuery({ queryKey: ["nsi", "batches"], queryFn: nsi.batches, enabled: manager });
  const run = async (key: string, fn: () => Promise<void>) => {
    setBusy(key);
    try {
      await fn();
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setBusy("");
    }
  };
  const pick = (f?: File) => f && void run("import", async () => setRep(await nsi.check(f)));
  return (
    <>
      <PageHeader title={t("Import / Eksport")} description={t("1C ga hech narsa yozilmaydi — natija Excel'ga chiqadi.")} />
      <div className="grid gap-3 sm:grid-cols-2">
        {Object.entries(KINDS).filter(([k]) => SECTION_FILE[k].some((s) => boot.me.sections.includes(s))).map(([k, name]) => {
          const row = b.data?.find((x) => x.kind === k);
          const secs = SECTION_FILE[k].filter((s) => boot.me.sections.includes(s));
          const total = secs.reduce((a, s) => a + boot.counts[s].total, 0);
          const done = secs.reduce((a, s) => a + boot.counts[s].done, 0);
          return (
            <Card key={k} className="gap-3 p-5">
              <div className="flex items-start gap-3"><FileSpreadsheet className="size-5 shrink-0 text-success" /><div className="min-w-0 flex-1"><div className="font-medium">{name}</div>
                <div className="truncate text-xs text-muted-foreground">{row ? `${row.by} · ${fmtDT(row.at)}` : total ? `${fmtNum(done)} / ${fmtNum(total)}` : t("Yuklanmagan")}</div></div></div>
              <Bars done={done} total={total} />
              <div className="grid gap-2 sm:grid-cols-2">
                <Button variant="outline" className="h-11" disabled={!total || !!busy} onClick={() => void run(`${k}-o`, () => nsi.export(k, "original"))}><FileSpreadsheet />{busy === `${k}-o` ? t("Tekshirilmoqda…") : t("Asl fayl")}</Button>
                <Button variant="outline" className="h-11" disabled={!total || !!busy} onClick={() => void run(k, () => nsi.export(k))}><Download />{busy === k ? t("Tekshirilmoqda…") : t("Qarorlar bilan")}</Button>
              </div>
              <p className="text-xs text-muted-foreground">{tip("export")}</p>
            </Card>
          );
        })}
      </div>
      <p className="mt-2 text-xs text-muted-foreground">{t("Asl fayl ko'rinishida, ✎ ustunlari to'ldirilgan; «Журнал» varag'ida kim va qachon.")}</p>
      {manager && (
        <Card className="mt-5 gap-3 border-dashed p-6 text-center" onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); pick(e.dataTransfer.files[0]); }}>
          <Upload className="mx-auto size-7 text-muted-foreground" />
          <div className="font-medium">{t("Excel faylni yuklang")}</div>
          <p className="mx-auto max-w-xl text-sm text-muted-foreground">{t("5 ta fayldan biri: omborlar, tovarlar, birliklar, dubllar yoki birlashtirilganlar. Avval tekshiriladi, keyin siz tasdiqlaysiz.")}</p>
          <input ref={input} type="file" accept=".xlsx" hidden onChange={(e) => { pick(e.target.files?.[0]); e.target.value = ""; }} />
          <Button className="mx-auto h-11" disabled={!!busy} onClick={() => input.current?.click()}>{busy === "import" ? t("Tekshirilmoqda…") : t("Fayl tanlash")}</Button>
          <p className="mx-auto max-w-xl text-xs text-muted-foreground">{tip("import")}</p>
        </Card>
      )}
      <Dialog open={!!rep} onOpenChange={(v) => { if (!v) setRep(null); }}>
        <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-2xl">
          <DialogHeader><DialogTitle>{rep?.filename}</DialogTitle></DialogHeader>
          <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="border-b text-left text-xs text-muted-foreground">{["Bo'lim", "Qatorlar", "Yangi", "O'zgargan", "Qayta ko'riladi", "Faylda yo'q", "Qarorlar (faylda)"].map((h) => <th key={h} className="px-2 py-2 font-medium">{t(h)}</th>)}</tr></thead>
            <tbody>{rep && Object.entries(rep.sections).map(([s, x]) => <tr key={s} className="border-b last:border-0"><td className="px-2 py-2">{SEC[s as Section]}</td>{[x.rows, x.new, x.changed, x.recheck, x.missing, x.decisions].map((v, i) => <td key={i} className="px-2 py-2 font-mono">{fmtNum(v)}</td>)}</tr>)}</tbody></table></div>
          {rep?.warnings.map((w) => <p key={w} className="flex gap-2 rounded-lg bg-warning/10 px-3 py-2 text-sm"><TriangleAlert className="mt-0.5 size-4 shrink-0 text-warning" />{w}</p>)}
          <p className="text-xs text-muted-foreground">{t("Yozilganidan keyin ham qarorlar saqlanadi; manbasi o'zgargan qaror «Qayta ko'rish» ga tushadi.")}</p>
          <DialogFooter><Button variant="outline" className="h-11" onClick={() => setRep(null)}>{t("Bekor qilish")}</Button>
            <Button className="h-11" disabled={!!busy} onClick={() => rep && void run("apply", async () => { await nsi.apply(rep.token, rep.filename); setRep(null); toast.success(t("Yuklandi")); void qc.invalidateQueries({ queryKey: ["nsi"] }); })}>{busy === "apply" ? t("Saqlanmoqda…") : t("Yozish")}</Button></DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}

/* ------------------------------------------------------------------ dostup */
interface Draft { id?: number; mode: "new" | "existing"; username: string; first_name: string; last_name: string; level: Level; sections: Section[]; note: string }
const NEW: Draft = { mode: "new", username: "", first_name: "", last_name: "", level: "editor", sections: [], note: "" };
export function AccessView() {
  const t = useT();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["nsi", "users"], queryFn: nsi.users });
  const [d, setD] = useState<Draft | null>(null);
  const [cred, setCred] = useState<{ username: string; password: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const act = async (fn: () => Promise<AccessRow | void>) => {
    setBusy(true);
    try {
      const r = await fn();
      if (r?.password) setCred({ username: r.username, password: r.password });
      setD(null);
      await qc.invalidateQueries({ queryKey: ["nsi", "users"] });
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };
  const save = () => d && act(() => d.id ? nsi.patchUser(d.id, { level: d.level, sections: d.sections, note: d.note, first_name: d.first_name, last_name: d.last_name })
    : nsi.addUser({ level: d.level, sections: d.sections, note: d.note, ...(d.mode === "existing" ? { existing: d.username } : { username: d.username, first_name: d.first_name, last_name: d.last_name }) }));
  const toggle = (s: Section) => d && setD({ ...d, sections: d.sections.includes(s) ? d.sections.filter((x) => x !== s) : [...d.sections, s] });
  return (
    <>
      <PageHeader title={t("Dostup")} actions={<Button className="h-11 sm:h-9" onClick={() => setD(NEW)}><Plus />{t("Foydalanuvchi qo'shish")}</Button>} />
      {q.data?.length === 0 && <EmptyState icon={KeyRound} title={t("Yozuvlar yo'q")} />}
      <div className="grid gap-3 lg:grid-cols-2">
        {q.data?.map((u) => (
          <Card key={u.id} className="gap-3 p-5">
            <div className="flex items-start gap-2"><div className="min-w-0 flex-1"><div className="truncate font-medium">{u.name}</div><div className="truncate font-mono text-xs text-muted-foreground">{u.username}</div></div>
              <Badge variant="outline">{t(LEVELS[u.level])}</Badge>{!u.active && <Badge variant="destructive">{t("Bloklangan")}</Badge>}</div>
            <div className="flex flex-wrap gap-1.5">{u.level === "manager" ? <Badge variant="secondary">{t("Barcha bo'limlar")}</Badge> : u.sections.map((s) => <Badge key={s} variant="secondary">{label(s, t)}</Badge>)}</div>
            <div className="text-xs text-muted-foreground">{u.ack_at ? `${t("Ogohlantirishni qabul qilgan")}: ${fmtDT(u.ack_at)}` : t("Qabul qilmagan")} · {t("Oxirgi faollik")}: {fmtDT(u.last_login)}{u.note && ` · ${u.note}`}</div>
            <div className="flex flex-wrap gap-2">
              <Button variant="outline" className="h-10 sm:h-8" onClick={() => setD({ id: u.id, mode: "new", username: u.username, first_name: u.first_name, last_name: u.last_name, level: u.level, sections: u.sections, note: u.note })}>{t("Tahrirlash")}</Button>
              <Button variant="ghost" className="h-10 sm:h-8" disabled={busy} onClick={() => { if (confirm(`${t("Yangi parol")}: ${u.name}?`)) void act(() => nsi.patchUser(u.id, { reset: true })); }}><KeyRound />{t("Yangi parol")}</Button><InfoTip k="reset" className="self-center" />
              <Button variant="ghost" className="h-10 sm:h-8" disabled={busy} onClick={() => void act(() => nsi.patchUser(u.id, { active: !u.active }))}>{t(u.active ? "Bloklash" : "Ochish")}</Button>
              <Button variant="ghost" className="h-10 text-destructive sm:h-8" disabled={busy} onClick={() => { if (confirm(`${t("Ruxsatni olish")}: ${u.name}?`)) void act(() => nsi.delUser(u.id)); }}><Trash2 />{t("Ruxsatni olish")}</Button>
            </div>
          </Card>
        ))}
      </div>
      <Dialog open={!!d} onOpenChange={(v) => { if (!v) setD(null); }}>
        <DialogContent className="max-h-[92dvh] overflow-y-auto sm:max-w-xl">
          <DialogHeader><DialogTitle>{d?.id ? d.username : t("Foydalanuvchi qo'shish")}</DialogTitle></DialogHeader>
          {d && (
            <div className="grid gap-4">
              {!d.id && <div className="grid grid-cols-2 gap-2">{(["new", "existing"] as const).map((m) => <Button key={m} variant={d.mode === m ? "default" : "outline"} className="h-11" onClick={() => setD({ ...d, mode: m })}>{t(m === "new" ? "Yangi login" : "Mavjud login")}</Button>)}</div>}
              {!d.id && <label className="grid gap-1 text-sm">{t("Login")}<Input className="h-11 text-base sm:text-sm" value={d.username} onChange={(e) => setD({ ...d, username: e.target.value })} autoComplete="off" /></label>}
              {(d.id || d.mode === "new") && <div className="grid gap-3 sm:grid-cols-2"><label className="grid gap-1 text-sm">{t("Ism")}<Input className="h-11" value={d.first_name} onChange={(e) => setD({ ...d, first_name: e.target.value })} /></label><label className="grid gap-1 text-sm">{t("Familiya")}<Input className="h-11" value={d.last_name} onChange={(e) => setD({ ...d, last_name: e.target.value })} /></label></div>}
              <label className="grid gap-1 text-sm"><span className="inline-flex items-center">{t("Daraja")}<InfoTip k="level" /></span><select className={selectCls} value={d.level} onChange={(e) => setD({ ...d, level: e.target.value as Level })}>{Object.entries(LEVELS).map(([k, v]) => <option key={k} value={k}>{t(v)}</option>)}</select></label>
              {d.level !== "manager" && (
                <div className="grid gap-3"><div className="text-sm">{t("Ko'rinadigan bo'limlar")}</div>
                  {GROUPS.map((g) => <div key={g.key}><div className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">{t(g.key)}</div><div className="grid grid-cols-2 gap-1.5">
                    {g.sections.map((s) => <label key={s} className="flex min-h-11 items-center gap-2 rounded-lg border px-3 text-sm"><Checkbox checked={d.sections.includes(s)} onCheckedChange={() => toggle(s)} />{SEC[s]}</label>)}</div></div>)}
                </div>
              )}
              <label className="grid gap-1 text-sm">{t("Izoh")}<Input className="h-11" value={d.note} onChange={(e) => setD({ ...d, note: e.target.value })} /></label>
            </div>
          )}
          <DialogFooter><Button variant="outline" className="h-11" onClick={() => setD(null)}>{t("Bekor qilish")}</Button><Button className="h-11" disabled={busy} onClick={() => void save()}>{t("Saqlash")}</Button></DialogFooter>
        </DialogContent>
      </Dialog>
      <Dialog open={!!cred} onOpenChange={(v) => { if (!v) setCred(null); }}>
        <DialogContent><DialogHeader><DialogTitle>{t("Vaqtinchalik parol (bir marta ko'rsatiladi)")}</DialogTitle></DialogHeader>
          <div className="rounded-lg bg-muted p-4 font-mono text-sm"><div>{cred?.username}</div><div className="mt-1 text-lg">{cred?.password}</div></div>
          <DialogFooter><Button className="h-11" onClick={() => { void navigator.clipboard?.writeText(`${cred?.username}\n${cred?.password}`); toast.success(t("Nusxa olindi")); }}><Copy />{t("Nusxa olish")}</Button></DialogFooter></DialogContent>
      </Dialog>
    </>
  );
}
