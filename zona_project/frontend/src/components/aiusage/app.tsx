"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, Apple, Coins, Copy, Cpu, KeyRound, Laptop, MonitorSmartphone, Plus, RefreshCw, Search, ShieldAlert, Sparkles, Trash2, Zap } from "lucide-react";
import { useDeferredValue, useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { toast } from "sonner";

import { CHART, ChartCard, SERIES, axisProps, tooltipStyle } from "@/components/charts/chart-kit";
import { EmptyState, ErrorState, Page, PageHeader, StatCard } from "@/components/common/page";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { api, errorMessage } from "@/lib/api/client";
import { fmtDT, fmtNum } from "@/lib/format";
import { cn } from "@/lib/utils";

/* ------------------------------------------------------------------ API */
interface Totals { input: number; output: number; cache_write: number; cache_write_1h: number; cache_read: number; requests: number; cost_usd: number;
  active_seconds: number; new_tokens: number; all_tokens: number }
interface UserRef { id: number; full_name: string; email: string; telegram: string; role: string }
interface DeviceRow { id: number; uuid: string; hostname: string; os_user: string; os: string; platform: string; model: string;
  owner: UserRef | null; account: { id: number; email: string; organization_name: string } | null; account_seen_at: string | null;
  status: string; agent_version: string; otel: boolean; last_seen_at: string | null; created_at: string }
interface AccountRow { id: number; email: string; organization_name: string; plan?: string; monthly_cost_usd?: string | null;
  last_used_at: string | null; week: Totals; limit?: number | null; pct?: number | null; tip?: string }
interface Point extends Totals { t: string; model: string }
/** admin — hamma qurilma va akkauntlar; me — xodimning faqat o'z qurilmalari. */
export type Scope = "admin" | "me";

const B = "aiusage/";
const base = (scope: Scope) => (scope === "me" ? `${B}me/` : B);
const get = async <T,>(u: string) => (await api.get<T>(B + u)).data;  // administrator ro'yxatlari
const PLANS: Record<string, string> = { "": "—", pro: "Pro", max: "Max", ultra: "Ultra", team_standard: "Team Standard", team_premium: "Team Premium", enterprise: "Enterprise", api: "API" };
const M = (n: number) => (n >= 1e9 ? `${fmtNum(n / 1e9, 2)} mlrd` : n >= 1e6 ? `${fmtNum(n / 1e6, 1)} mln` : n >= 1e3 ? `${fmtNum(n / 1e3, 1)} ming` : fmtNum(n));
const USD = (n: number) => `$${fmtNum(n, n < 10 ? 2 : 0)}`;
const shortModel = (m: string) => m.replace(/^claude-/, "").replace(/-\d{8}$/, "");
const ago = (s: string | null) => (s ? fmtDT(s) : "—");
function online(s: string | null) {
  if (!s) return "off";
  const m = (Date.now() - new Date(s).getTime()) / 60000;
  return m < 30 ? "on" : m < 48 * 60 ? "idle" : "off";
}

/* ------------------------------------------------------------------ qurilmani ulash */
function EnrollDialog({ open, onOpenChange, scope }: { open: boolean; onOpenChange: (v: boolean) => void; scope: Scope }) {
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const dq = useDeferredValue(q);
  const [owner, setOwner] = useState<UserRef | null>(null);
  const [res, setRes] = useState<{ code: string; expires_at: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const users = useQuery({ queryKey: ["aiu", "users", dq], queryFn: () => get<UserRef[]>(`users/?q=${encodeURIComponent(dq)}`), enabled: open && !res && scope === "admin" });
  const origin = typeof window !== "undefined" ? window.location.origin : "";
  const win = res ? `& ([scriptblock]::Create((irm ${origin}/api/aiusage/install.ps1))) -Code ${res.code}` : "";
  const mac = res ? `curl -fsSL ${origin}/api/aiusage/install.sh | bash -s -- ${res.code}` : "";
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
  const copy = (t: string) => { void navigator.clipboard?.writeText(t); toast.success("Nusxa olindi"); };
  return (
    <Dialog open={open} onOpenChange={close}>
      <DialogContent className="max-h-[92dvh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Qurilmani ulash</DialogTitle>
          <DialogDescription>{scope === "admin" ? "Qurilma egasini tanlang — kod va bitta buyruq chiqadi." : "Kod va bitta buyruq chiqadi."} Buyruqni o&apos;sha kompyuterda ishga tushiring: qurilmani ro&apos;yxatdan o&apos;tkazadi va darhol oxirgi 30 kunlik sarfni yuboradi.</DialogDescription>
        </DialogHeader>
        {!res ? (
          scope === "admin" ? (
            <div className="grid gap-3">
              <div className="relative"><Search className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
                <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Xodim: ism, email yoki Telegram" className="h-11 pl-9 text-base sm:text-sm" /></div>
              <div className="max-h-64 overflow-y-auto rounded-lg border">
                {users.data?.map((u) => (
                  <button key={u.id} type="button" onClick={() => setOwner(owner?.id === u.id ? null : u)}
                    className={cn("flex w-full flex-col items-start border-b px-3 py-2.5 text-left last:border-0 hover:bg-muted", owner?.id === u.id && "bg-primary/10")}>
                    <span className="text-sm font-medium">{u.full_name}</span>
                    <span className="text-xs text-muted-foreground">{[u.email, u.telegram && `@${u.telegram}`].filter(Boolean).join(" · ")}</span>
                  </button>
                ))}
                {users.data?.length === 0 && <div className="p-4 text-center text-sm text-muted-foreground">Topilmadi. Xodim saytda o&apos;zi ro&apos;yxatdan o&apos;tishi mumkin: /register</div>}
              </div>
              <p className="text-xs text-muted-foreground">Egasini keyin ham biriktirish mumkin. Kod 24 soat amal qiladi va bir marta ishlaydi.</p>
            </div>
          ) : <p className="text-sm text-muted-foreground">Kod 24 soat amal qiladi va bir marta ishlaydi. Qurilma sizning hisobingizga bog&apos;lanadi.</p>
        ) : (
          <div className="grid gap-4">
            <div className="rounded-xl bg-muted p-4 text-center"><div className="text-xs text-muted-foreground">Kod (24 soat)</div><div className="mt-1 font-mono text-3xl font-semibold tracking-widest">{res.code}</div></div>
            {[["Windows — PowerShell'da", win, MonitorSmartphone], ["Mac — Terminal'da", mac, Apple]].map(([label, cmd, Icon]) => {
              const I = Icon as typeof Apple;
              return (
                <div key={label as string} className="grid gap-1.5">
                  <div className="flex items-center gap-2 text-sm font-medium"><I className="size-4" />{label as string}</div>
                  <div className="flex items-start gap-2 rounded-lg border bg-card p-3">
                    <code className="min-w-0 flex-1 break-all font-mono text-xs leading-relaxed">{cmd as string}</code>
                    <Button type="button" variant="outline" size="sm" onClick={() => copy(cmd as string)}><Copy />Nusxa</Button>
                  </div>
                </div>
              );
            })}
            <ul className="grid gap-1 text-xs text-muted-foreground">
              <li>• Administrator huquqi kerak emas. Python o&apos;rnatish kerak emas.</li>
              <li>• Faqat token sonlari va Claude akkaunti (email) yuboriladi: suhbat matni, fayllar va parollar o&apos;qilmaydi.</li>
              <li>• O&apos;rnatilgach Claude Code&apos;ni qayta oching — telemetriya ham ishga tushadi. Keyin har 15 daqiqada yuboradi.</li>
            </ul>
          </div>
        )}
        <DialogFooter>
          {!res ? <Button className="h-11" disabled={busy} onClick={() => void make()}><KeyRound />Kod yaratish</Button> : <Button className="h-11" onClick={() => close(false)}>Tayyor</Button>}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/* ------------------------------------------------------------------ sahifa */
const RANGES = [[7, "7 kun"], [30, "30 kun"], [90, "90 kun"]] as const;
type Metric = "cost_usd" | "new_tokens" | "cache_read" | "requests";
const METRICS: [Metric, string][] = [["cost_usd", "API narxi ($)"], ["new_tokens", "Yangi token"], ["cache_read", "Kesh o'qish"], ["requests", "So'rovlar"]];

export function AiUsageApp({ scope = "admin" }: { scope?: Scope }) {
  const qc = useQueryClient();
  const P = base(scope);
  const admin = scope === "admin";
  const [days, setDays] = useState<number>(30);
  const [metric, setMetric] = useState<Metric>("cost_usd");
  const [enroll, setEnroll] = useState(false);
  const [dev, setDev] = useState<string>("");
  const get = async <T,>(u: string) => (await api.get<T>(P + u)).data;
  const ts = useQuery({ queryKey: ["aiu", scope, "ts", days, dev], queryFn: () => get<{ points: Point[] }>(`timeseries/?days=${days}&step=hour${dev ? `&device=${dev}` : ""}`) });
  const devices = useQuery({ queryKey: ["aiu", scope, "devices"], queryFn: () => get<DeviceRow[]>("devices/"), refetchInterval: 60_000 });
  const accounts = useQuery({ queryKey: ["aiu", scope, "limits"], queryFn: () => get<AccountRow[]>(admin ? "limits/" : "accounts/"), refetchInterval: 60_000 });
  const perDev = useQuery({ queryKey: ["aiu", scope, "sum-dev", days], queryFn: () => get<{ groups: (Totals & { key: number })[] }>(`summary/?period=${days <= 7 ? "week" : "month"}&group=device`) });

  const pts = useMemo(() => (ts.data?.points ?? []).filter((p) => !p.model.includes("synthetic")), [ts.data]);
  const models = useMemo(() => [...new Set(pts.map((p) => shortModel(p.model)))], [pts]);
  const total = useMemo(() => pts.reduce((a, p) => ({ cost: a.cost + p.cost_usd, fresh: a.fresh + p.new_tokens, cache: a.cache + p.cache_read, req: a.req + p.requests }), { cost: 0, fresh: 0, cache: 0, req: 0 }), [pts]);
  const daily = useMemo(() => {
    const m = new Map<string, Record<string, number | string>>();
    for (const p of pts) {
      const d = p.t.slice(0, 10);
      const row = m.get(d) ?? { d: `${d.slice(8, 10)}.${d.slice(5, 7)}` };
      const k = shortModel(p.model);
      row[k] = ((row[k] as number) ?? 0) + p[metric];
      m.set(d, row);
    }
    return [...m.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([, v]) => v);
  }, [pts, metric]);
  const heat = useMemo(() => {  // hafta kuni × soat
    const g = Array.from({ length: 7 }, () => Array(24).fill(0) as number[]);
    for (const p of pts) { const t = new Date(p.t); g[(t.getDay() + 6) % 7][t.getHours()] += p[metric]; }
    const max = Math.max(1, ...g.flat());
    return { g, max };
  }, [pts, metric]);
  const subs = (accounts.data ?? []).reduce((a, x) => a + Number(x.monthly_cost_usd || 0), 0);
  const devName = (id: number) => { const d = devices.data?.find((x) => x.id === id); return d ? `${d.hostname}${admin && d.owner ? ` · ${d.owner.full_name.split(" ")[0]}` : ""}` : `#${id}`; };
  const fmt = (v: number) => (metric === "cost_usd" ? USD(v) : M(v));

  const patchAccount = async (id: number, body: object) => {
    try { await api.patch(`${B}accounts/${id}/`, body); void qc.invalidateQueries({ queryKey: ["aiu", "limits"] }); toast.success("Saqlandi"); } catch (e) { toast.error(errorMessage(e)); }
  };
  const revoke = async (d: DeviceRow) => {
    if (!confirm(`${d.hostname} / ${d.os_user}: qurilma tokeni bekor qilinsinmi? Sarf tarixi saqlanadi.`)) return;
    try { await api.delete(`${P}devices/${d.id}/`); void qc.invalidateQueries({ queryKey: ["aiu"] }); toast.success("Bekor qilindi"); } catch (e) { toast.error(errorMessage(e)); }
  };

  return (
    <Page>
      <PageHeader title={admin ? "AI sarfi" : "Mening AI sarfim"} description={admin ? "Claude akkauntlari va qurilmalarning token sarfi. Raqamlar taxminiy: faqat Claude Code sarfi qurilma bo'yicha ko'rinadi; claude.ai chat va telefon — akkauntning umumiy limitida." : "Sizning qurilmalaringizdagi Claude Code sarfi va qaysi Claude akkaunti ishlatilayotgani. Faqat sonlar yuboriladi — suhbat matni va fayllar emas."}
        actions={<>
          <div className="flex rounded-lg border p-0.5">{RANGES.map(([d, l]) => <button key={d} type="button" onClick={() => setDays(d)} className={cn("h-8 rounded-md px-3 text-sm", days === d ? "bg-accent text-primary" : "text-muted-foreground")}>{l}</button>)}</div>
          <Button variant="outline" size="icon" onClick={() => void qc.invalidateQueries({ queryKey: ["aiu"] })} aria-label="Yangilash"><RefreshCw /></Button>
          <Button onClick={() => setEnroll(true)}><Plus />Qurilmani ulash</Button>
        </>} />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard icon={Coins} label="API narxidagi qiymat" value={USD(total.cost)} hint={admin && subs ? `Obuna: ${USD(subs)}/oy · 1 $ obunaga ≈ ${fmtNum(total.cost / Math.max(1, subs * days / 30), 1)} $` : `${days} kun`} tone="success" />
        <StatCard icon={Zap} label="Yangi token" value={M(total.fresh)} hint="input + output + kesh yozish" />
        <StatCard icon={Cpu} label="Kesh o'qish" value={M(total.cache)} hint="arzon, lekin limitga qisman ta'sir qiladi" />
        <StatCard icon={Activity} label="So'rovlar" value={fmtNum(total.req)} hint={`${devices.data?.filter((d) => d.status === "active").length ?? 0} ta faol qurilma`} />
      </div>

      <ChartCard className="mt-4" title="Kunlik sarf — model bo'yicha" actions={
        <div className="flex flex-wrap gap-1">{METRICS.map(([k, l]) => <button key={k} type="button" onClick={() => setMetric(k)} className={cn("h-7 rounded-md px-2.5 text-xs", metric === k ? "bg-primary text-primary-foreground" : "border text-muted-foreground")}>{l}</button>)}
          <select className="h-7 rounded-md border bg-background px-2 text-xs" value={dev} onChange={(e) => setDev(e.target.value)} aria-label="Qurilma">
            <option value="">Barcha qurilmalar</option>{devices.data?.map((d) => <option key={d.id} value={d.id}>{devName(d.id)}</option>)}</select></div>}>
        {ts.isError ? <ErrorState title="Yuklanmadi" hint={errorMessage(ts.error)} /> : ts.isPending ? <Skeleton className="h-72" /> : daily.length === 0 ? <EmptyState icon={Sparkles} title="Hali ma'lumot yo'q" hint={admin ? "«Qurilmani ulash» bilan birinchi kompyuterni ulang." : "«Qurilmani ulash» tugmasini bosing va chiqqan buyruqni kompyuteringizda ishga tushiring."} /> : (
          <div className="h-72"><ResponsiveContainer width="100%" height="100%">
            <BarChart data={daily} margin={{ left: -4, right: 4, top: 4 }}>
              <CartesianGrid vertical={false} stroke={CHART.grid} /><XAxis dataKey="d" {...axisProps} minTickGap={16} /><YAxis {...axisProps} tickFormatter={(v) => fmt(Number(v))} width={64} />
              <Tooltip {...tooltipStyle} formatter={(v) => fmt(Number(v))} /><Legend wrapperStyle={{ fontSize: 12 }} />
              {models.map((m, i) => <Bar key={m} dataKey={m} stackId="a" fill={SERIES[i % SERIES.length]} radius={i === models.length - 1 ? [4, 4, 0, 0] : 0} />)}
            </BarChart></ResponsiveContainer></div>)}
      </ChartCard>

      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <ChartCard title="Qachon ishlatiladi — hafta kuni × soat" description="Rang to'qligi — tanlangan ko'rsatkich">
          <div className="overflow-x-auto"><div className="grid min-w-[400px] gap-[3px]" style={{ gridTemplateColumns: "28px repeat(24, minmax(0,1fr))" }}>
            <span />{Array.from({ length: 24 }, (_, h) => <span key={h} className="text-center text-[10px] text-muted-foreground">{h % 3 === 0 ? h : ""}</span>)}
            {heat.g.map((row, d) => [<span key={`l${d}`} className="text-[11px] text-muted-foreground">{["Du", "Se", "Ch", "Pa", "Ju", "Sh", "Ya"][d]}</span>,
              ...row.map((v, h) => <span key={`${d}-${h}`} title={`${["Du", "Se", "Ch", "Pa", "Ju", "Sh", "Ya"][d]} ${h}:00 — ${fmt(v)}`} className="aspect-square rounded-[3px]"
                style={{ background: v ? `color-mix(in srgb, var(--chart-1) ${Math.round(15 + 85 * v / heat.max)}%, transparent)` : "var(--muted)" }} />)])}
          </div></div>
        </ChartCard>
        <ChartCard title="Qurilmalar solishtiruvi" description={`${days <= 7 ? "7" : "30"} kun, API narxi`}>
          {perDev.data?.groups.length ? (
            <div className="h-64"><ResponsiveContainer width="100%" height="100%">
              <BarChart layout="vertical" data={[...perDev.data.groups].sort((a, b) => b.cost_usd - a.cost_usd).slice(0, 10).map((g) => ({ n: devName(g.key), v: g.cost_usd }))} margin={{ left: 8, right: 16 }}>
                <XAxis type="number" {...axisProps} tickFormatter={(v) => USD(Number(v))} /><YAxis type="category" dataKey="n" {...axisProps} width={150} />
                <Tooltip {...tooltipStyle} formatter={(v) => USD(Number(v))} /><Bar dataKey="v" fill={CHART.violet} radius={[0, 4, 4, 0]} />
              </BarChart></ResponsiveContainer></div>) : <EmptyState icon={Laptop} title="Qurilma yo'q" />}
        </ChartCard>
      </div>

      <h2 className="mb-3 mt-8 text-[11px] font-semibold uppercase tracking-[0.12em] text-muted-foreground">{admin ? "Akkauntlar va haftalik limit" : "Ishlatilgan Claude akkauntlari"}</h2>
      <div className="grid gap-3 lg:grid-cols-2">
        {accounts.data?.map((a) => (
          <Card key={a.id} className="gap-3 p-5">
            <div className="flex items-start gap-2"><div className="min-w-0 flex-1"><div className="truncate font-medium">{a.email}</div>
              <div className="truncate text-xs text-muted-foreground">{a.organization_name || "—"} · oxirgi faollik {ago(a.last_used_at)}</div></div>
              {admin && <>
                <select aria-label="Tarif" className="h-8 rounded-md border bg-background px-2 text-xs" value={a.plan ?? ""} onChange={(e) => void patchAccount(a.id, { plan: e.target.value })}>
                  {Object.entries(PLANS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
                <Input aria-label="Oylik narx, $" className="h-8 w-20 text-xs" placeholder="$/oy" defaultValue={a.monthly_cost_usd ?? ""}
                  onBlur={(e) => { if (e.target.value !== (a.monthly_cost_usd ?? "")) void patchAccount(a.id, { monthly_cost_usd: e.target.value || null }); }} /></>}</div>
            {admin ? (
              <div><div className="mb-1 flex justify-between text-xs text-muted-foreground"><span>7 kun: {M(a.week.new_tokens)} yangi token · {USD(a.week.cost_usd)}</span><span>{a.pct == null ? "limit noma'lum" : `${a.pct}%`}</span></div>
                <div className="h-2 overflow-hidden rounded-full bg-muted"><div className={cn("h-full rounded-full", a.pct == null ? "bg-muted-foreground/30" : a.pct > 85 ? "bg-destructive" : a.pct >= 60 ? "bg-warning" : "bg-success")} style={{ width: `${Math.min(100, a.pct ?? 0)}%` }} /></div></div>
            ) : <div className="text-xs text-muted-foreground">7 kun (sizning qurilmalaringizda): {M(a.week.new_tokens)} yangi token · {USD(a.week.cost_usd)}</div>}
            {a.tip && <div className="flex items-center gap-2 text-xs"><ShieldAlert className="size-3.5 text-warning" />{a.tip}</div>}
          </Card>
        ))}
        {accounts.data?.length === 0 && <EmptyState icon={KeyRound} title="Akkaunt yo'q" hint="Qurilma ulanganda akkaunt o'zi qo'shiladi." />}
      </div>

      <h2 className="mb-3 mt-8 text-[11px] font-semibold uppercase tracking-[0.12em] text-muted-foreground">Qurilmalar</h2>
      <div className="overflow-x-auto rounded-xl border bg-card"><table className="w-full min-w-[820px] text-sm">
        <thead><tr className="border-b text-left text-xs text-muted-foreground">{(admin ? ["Qurilma", "Xodim", "Claude akkaunti", "Telemetriya", "Oxirgi signal", ""] : ["Qurilma", "Claude akkaunti", "Telemetriya", "Oxirgi signal", ""]).map((h) => <th key={h} className="px-4 py-2 font-medium">{h}</th>)}</tr></thead>
        <tbody>{devices.data?.map((d) => {
          const st = online(d.last_seen_at);
          return (
            <tr key={d.id} className={cn("border-b last:border-0", d.status === "revoked" && "opacity-50")}>
              <td className="px-4 py-2.5"><div className="flex items-center gap-2"><span className={cn("size-2 rounded-full", st === "on" ? "bg-success" : st === "idle" ? "bg-warning" : "bg-destructive")} />
                {d.platform === "mac" ? <Apple className="size-4" /> : <MonitorSmartphone className="size-4" />}<span className="font-medium">{d.hostname}</span><span className="text-xs text-muted-foreground">/ {d.os_user}</span></div>
                <div className="pl-6 text-xs text-muted-foreground">{d.os}{d.model ? ` · ${d.model}` : ""}</div></td>
              {admin && <td className="px-4 py-2.5">{d.owner ? <><div>{d.owner.full_name}</div><div className="text-xs text-muted-foreground">{[d.owner.email, d.owner.telegram && `@${d.owner.telegram}`].filter(Boolean).join(" · ")}</div></> : <span className="text-muted-foreground">—</span>}</td>}
              <td className="px-4 py-2.5">{d.account ? <><div className="text-xs">{d.account.email}</div><div className="text-[11px] text-muted-foreground">{ago(d.account_seen_at)}</div></> : <span className="text-muted-foreground">—</span>}</td>
              <td className="px-4 py-2.5">{d.otel ? <Badge variant="outline" className="border-success/40 text-success">yoqilgan</Badge> : <Badge variant="outline">faqat log</Badge>}</td>
              <td className="px-4 py-2.5 text-xs">{ago(d.last_seen_at)}{d.status === "revoked" && <div className="text-destructive">bekor qilingan</div>}</td>
              <td className="px-4 py-2.5 text-right">{d.status !== "revoked" && <Button variant="ghost" size="sm" className="text-destructive" onClick={() => void revoke(d)}><Trash2 />Bekor qilish</Button>}</td>
            </tr>);
        })}</tbody></table>
        {devices.data?.length === 0 && <div className="p-8 text-center text-sm text-muted-foreground">Hali qurilma ulanmagan</div>}
      </div>
      <EnrollDialog open={enroll} onOpenChange={setEnroll} scope={scope} />
      <div className="h-6" />
    </Page>
  );
}
