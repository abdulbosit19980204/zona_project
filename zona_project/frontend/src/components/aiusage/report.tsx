"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, FileSpreadsheet, Printer } from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { toast } from "sonner";

import { CHART, ChartCard, axisProps, tooltipStyle } from "@/components/charts/chart-kit";
import { ErrorState, Page, PageHeader } from "@/components/common/page";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { api, errorMessage } from "@/lib/api/client";
import { fmtNum } from "@/lib/format";
import { cn } from "@/lib/utils";

import { useT } from "./i18n";

interface Tt { new_tokens: number; cache_read: number; requests: number; cost_usd: number; all_tokens: number; active_hours: number }
interface U { id: number; full_name: string; email: string }
interface Rep {
  from: string; to: string; generated_at: string;
  total: Tt & { sessions: number; active_days: number; people: number; devices: number; accounts: number };
  people: (Tt & { owner: U | null; key: number | "none"; sessions: number; active_days: number; devices: { id: number; hostname: string; revoked: boolean }[];
    accounts: string[]; top_projects: string[]; top_tools: string[]; share: number })[];
  accounts: (Tt & { id: number | null; email: string | null; plan: string; monthly_cost_usd?: number | null; subscription_usd: number | null; value_x: number | null; people: string[] })[];
  projects: (Tt & { key: string; people: number })[]; tools: (Tt & { key: string; people: number })[]; models: (Tt & { key: string })[];
  devices: (Tt & { id: number; hostname: string; revoked: boolean; owner: U | null })[];
  days: (Tt & { day: string })[]; months: (Tt & { month: string; people: number })[];
}

const M = (n: number) => (n >= 1e9 ? `${fmtNum(n / 1e9, 2)} mlrd` : n >= 1e6 ? `${fmtNum(n / 1e6, 1)} mln` : n >= 1e3 ? `${fmtNum(n / 1e3, 1)} ming` : fmtNum(n));
const USD = (n: number) => `$${fmtNum(n, n < 10 ? 2 : 0)}`;
const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const PLANS: Record<string, string> = { pro: "Pro", max: "Max", ultra: "Ultra", team_standard: "Team Standard", team_premium: "Team Premium", enterprise: "Enterprise", api: "API" };

function presetRange(p: string): [string, string] {
  const n = new Date();
  const y = n.getFullYear(), m = n.getMonth();
  switch (p) {
    case "prev": return [iso(new Date(y, m - 1, 1)), iso(new Date(y, m, 0))];
    case "30d": return [iso(new Date(n.getTime() - 29 * 864e5)), iso(n)];
    case "quarter": { const q = Math.floor(m / 3) * 3; return [iso(new Date(y, q, 1)), iso(n)]; }
    case "year": return [iso(new Date(y, 0, 1)), iso(n)];
    default: return [iso(new Date(y, m, 1)), iso(n)];
  }
}

function T({ head, rows, empty }: { head: string[]; rows: React.ReactNode[][]; empty?: string }) {
  const t = useT();
  if (!rows.length) return <p className="py-6 text-center text-sm text-muted-foreground">{t(empty ?? "Bu davrda ma'lumot yo'q")}</p>;
  return (
    <div className="overflow-x-auto"><table className="w-full text-sm">
      <thead><tr className="border-b bg-muted/40 text-left text-[11px] uppercase tracking-wide text-muted-foreground">{head.map((h, i) => <th key={i} className={cn("px-3 py-2 font-medium", i > 0 && "text-right")}>{h && t(h)}</th>)}</tr></thead>
      <tbody>{rows.map((r, i) => <tr key={i} className="break-inside-avoid border-b align-top last:border-0">{r.map((c, j) => <td key={j} className={cn("px-3 py-2", j > 0 && "text-right font-mono text-xs")}>{c}</td>)}</tr>)}</tbody>
    </table></div>
  );
}

function Share({ v }: { v: number }) {
  return <div className="flex items-center justify-end gap-2"><div className="h-1.5 w-16 overflow-hidden rounded-full bg-muted print:hidden"><div className="h-full rounded-full bg-primary" style={{ width: `${Math.min(100, v)}%` }} /></div>{fmtNum(v, 1)}%</div>;
}

export function ReportPage() {
  const t = useT();
  const [preset, setPreset] = useState("month");
  const [[from, to], setRange] = useState<[string, string]>(() => presetRange("month"));
  const [busy, setBusy] = useState(false);
  const q = useQuery({
    queryKey: ["aiu", "report", from, to],
    queryFn: async () => (await api.get<Rep>("aiusage/report/", { params: { from, to } })).data,
    placeholderData: (p) => p,
  });
  const R = q.data;
  const monthRows = useMemo(() => (R?.months ?? []).map((x) => ({ b: x.month.slice(5) + "." + x.month.slice(2, 4), cost: Math.round(x.cost_usd), tok: x.new_tokens })), [R]);
  const pick = (p: string) => { setPreset(p); if (p !== "custom") setRange(presetRange(p)); };
  const excel = async () => {
    setBusy(true);
    try {
      const r = await api.get<Blob>("aiusage/report/", { params: { from, to, export: "xlsx" }, responseType: "blob" });
      const url = URL.createObjectURL(r.data);
      const a = document.createElement("a");
      a.href = url; a.download = `AI_sarfi_${from}_${to}.xlsx`; a.click();
      setTimeout(() => URL.revokeObjectURL(url), 2000);
    } catch (e) { toast.error(errorMessage(e)); } finally { setBusy(false); }
  };
  const subTotal = (R?.accounts ?? []).reduce((s, a) => s + (a.subscription_usd ?? 0), 0);

  return (
    <Page>
      <PageHeader title={t("AI sarfi — rahbariyat hisoboti")}
        description={t("Tanlangan davrda kim, qaysi akkaunt va qurilmada, nimaga qancha ishlatgan. Bloklangan qurilmalar tarixi ham kiradi.")}
        actions={<div className="flex flex-wrap gap-2 print:hidden">
          <Button variant="outline" asChild><Link href="/ai"><ArrowLeft />{t("AI sarfi")}</Link></Button>
          <Button variant="outline" onClick={() => window.print()}><Printer />{t("Chop etish / PDF")}</Button>
          <Button onClick={() => void excel()} disabled={busy || !R}><FileSpreadsheet />{t("Excel")}</Button>
        </div>} />

      <div className="mb-5 flex flex-wrap items-center gap-2 print:hidden">
        <div className="inline-flex rounded-lg bg-muted p-0.5">
          {[["month", "Shu oy"], ["prev", "O'tgan oy"], ["30d", "30 kun"], ["quarter", "Chorak"], ["year", "Yil"], ["custom", "Davr"]].map(([k, l]) => (
            <button key={k} type="button" onClick={() => pick(k)} className={cn("rounded-md px-3 py-1.5 text-xs", preset === k ? "bg-background font-medium shadow-sm" : "text-muted-foreground")}>{t(l)}</button>))}
        </div>
        <Input type="date" value={from} max={to} onChange={(e) => { setPreset("custom"); setRange([e.target.value, to]); }} className="h-8 w-40 text-xs" />
        <span className="text-muted-foreground">—</span>
        <Input type="date" value={to} min={from} onChange={(e) => { setPreset("custom"); setRange([from, e.target.value]); }} className="h-8 w-40 text-xs" />
      </div>
      <p className="mb-4 hidden text-sm print:block">{t("Davr")}: {from} — {to}</p>

      {q.isError ? <ErrorState title={t("Yuklanmadi")} hint={errorMessage(q.error)} /> : !R ? <Skeleton className="h-96" /> : (
        <div className={cn("grid gap-5", q.isFetching && "opacity-70")}>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-8">
            {([["Yangi token", M(R.total.new_tokens)], ["API narxi ekvivalenti", USD(R.total.cost_usd)], ["Obuna (davr uchun)", subTotal ? USD(subTotal) : "—"],
              ["Qiymat", subTotal ? `${fmtNum(R.total.cost_usd / subTotal, 1)}×` : "—"], ["So'rovlar", fmtNum(R.total.requests)], ["Sessiyalar", fmtNum(R.total.sessions)],
              ["Faol xodimlar", fmtNum(R.total.people)], ["Faol kunlar", fmtNum(R.total.active_days)]] as const).map(([l, v]) => (
              <Card key={l} className="gap-1 px-4 py-3"><div className="text-[11px] text-muted-foreground">{t(l)}</div><div className="font-mono text-lg font-semibold">{v}</div></Card>))}
          </div>
          <p className="-mt-2 text-xs text-muted-foreground">{t("API narxi — shu tokenlar Anthropic API orqali ishlatilganda qancha turishi. Qiymat = API narxi / obuna narxi (akkauntlarda oylik narx kiritilgan bo'lsa).")}</p>

          <ChartCard title={t("Oylar bo'yicha (12 oy)")} description={t("Doimiy nazorat: oyma-oy API narxi ekvivalenti")}>
            <div className="h-56"><ResponsiveContainer width="100%" height="100%">
              <BarChart data={monthRows} margin={{ left: -4, right: 4, top: 4 }}>
                <CartesianGrid vertical={false} stroke={CHART.grid} /><XAxis dataKey="b" {...axisProps} /><YAxis {...axisProps} tickFormatter={(v) => USD(Number(v))} width={64} />
                <Tooltip {...tooltipStyle} formatter={(v) => USD(Number(v))} /><Bar dataKey="cost" name={t("API narxi")} fill={CHART.primary} radius={[4, 4, 0, 0]} isAnimationActive={false} />
              </BarChart></ResponsiveContainer></div>
          </ChartCard>

          <Card className="gap-0 p-0"><h3 className="border-b p-4 text-sm font-semibold">{t("Xodimlar")}</h3>
            <T head={["Xodim", "Yangi token", "API narxi", "Ulush", "So'rov", "Sessiya", "Faol kun"]} rows={R.people.map((p) => [
              <div key="n"><div className="font-medium">{p.owner?.full_name ?? t("Egasi biriktirilmagan")}</div>
                <div className="text-[11px] text-muted-foreground">{p.devices.map((d) => <span key={d.id} className="mr-2">{d.hostname}{d.revoked && <Badge variant="outline" className="ml-1 px-1 py-0 text-[9px]">{t("bloklangan")}</Badge>}</span>)}</div>
                {(p.top_projects.length > 0 || p.top_tools.length > 0) && <div className="text-[11px] text-muted-foreground">{[p.top_projects.length ? `${t("Loyihalar")}: ${p.top_projects.join(", ")}` : "", p.top_tools.length ? `${t("Nimaga")}: ${p.top_tools.join(", ")}` : ""].filter(Boolean).join(" · ")}</div>}</div>,
              M(p.new_tokens), USD(p.cost_usd), <Share key="s" v={p.share} />, fmtNum(p.requests), fmtNum(p.sessions), fmtNum(p.active_days)])} /></Card>

          <Card className="gap-0 p-0"><h3 className="border-b p-4 text-sm font-semibold">{t("Akkauntlar va obuna qiymati")}</h3>
            <T head={["Akkaunt", "Tarif", "Obuna (davr)", "API narxi", "Qiymat", "Yangi token", "So'rov"]} rows={R.accounts.map((a) => [
              <div key="n"><div className="font-medium">{a.email ?? t("(noma'lum)")}</div><div className="text-[11px] text-muted-foreground">{a.people.join(", ")}</div></div>,
              PLANS[a.plan] ?? (a.plan || "—"), a.subscription_usd != null ? USD(a.subscription_usd) : "—", USD(a.cost_usd), a.value_x != null ? `${fmtNum(a.value_x, 1)}×` : "—", M(a.new_tokens), fmtNum(a.requests)])} /></Card>

          <div className="grid gap-5 xl:grid-cols-2">
            <Card className="gap-0 p-0"><h3 className="border-b p-4 text-sm font-semibold">{t("Nimaga ishlatilgan (vosita, skill, MCP)")}</h3>
              <T head={["Vosita", "Yangi token", "API narxi", "So'rov", "Xodim"]} rows={R.tools.slice(0, 25).map((x) => [<span key="k" className="font-medium">{x.key === "chat" ? t("suhbat") : x.key}</span>, M(x.new_tokens), USD(x.cost_usd), fmtNum(x.requests), fmtNum(x.people)])} /></Card>
            <Card className="gap-0 p-0"><h3 className="border-b p-4 text-sm font-semibold">{t("Loyihalar")}</h3>
              <T head={["Loyiha", "Yangi token", "API narxi", "So'rov", "Xodim"]} rows={R.projects.slice(0, 25).map((x) => [<span key="k" className="font-medium">{x.key}</span>, M(x.new_tokens), USD(x.cost_usd), fmtNum(x.requests), fmtNum(x.people)])} /></Card>
            <Card className="gap-0 p-0"><h3 className="border-b p-4 text-sm font-semibold">{t("Modellar")}</h3>
              <T head={["Model", "Yangi token", "API narxi", "So'rov"]} rows={R.models.map((x) => [<span key="k" className="font-medium">{x.key.replace(/^claude-/, "")}</span>, M(x.new_tokens), USD(x.cost_usd), fmtNum(x.requests)])} /></Card>
            <Card className="gap-0 p-0"><h3 className="border-b p-4 text-sm font-semibold">{t("Qurilmalar (bloklanganlar ham)")}</h3>
              <T head={["Qurilma", "Yangi token", "API narxi", "So'rov"]} rows={R.devices.map((x) => [
                <div key="k"><span className="font-medium">{x.hostname}</span>{x.revoked && <Badge variant="outline" className="ml-1.5 border-warning/50 px-1 py-0 text-[9px] text-warning">{t("bloklangan")}</Badge>}
                  <div className="text-[11px] text-muted-foreground">{x.owner?.full_name ?? t("Egasi biriktirilmagan")}</div></div>, M(x.new_tokens), USD(x.cost_usd), fmtNum(x.requests)])} /></Card>
          </div>
          <p className="text-[11px] text-muted-foreground">{t("Tayyorlangan")}: {new Date(R.generated_at).toLocaleString()}</p>
        </div>)}
    </Page>
  );
}
