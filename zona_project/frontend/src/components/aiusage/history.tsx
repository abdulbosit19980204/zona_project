"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowRightLeft, History } from "lucide-react";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api/client";
import { fmtNum } from "@/lib/format";
import { cn } from "@/lib/utils";

import { LOCALE, useLang, useT } from "./i18n";

interface Ref { id: number | null; email: string }
interface UserRef { id: number; full_name: string }
interface SpanRow {
  id: number; device: { id: number; hostname: string; os_user: string; platform: string }; owner: UserRef | null;
  account: Ref; switched_from: Ref | null; start: string; end: string; minutes: number; new_tokens: number; cost_usd: number; requests: number;
}
interface StatRow {
  account: { id: number | null; email: string; plan: string; stage: string; week_pct: number | null; limits_at: string | null; limits_source: string };
  holder: UserRef | null; users: UserRef[]; new_tokens: number; cost_usd: number; requests: number; active_hours: number; active_days: number;
  devices: number; sessions: number; switches: number; span_hours: number; first_used: string | null; last_used: string | null;
}
interface Stats { accounts: StatRow[]; total: { new_tokens: number; cost_usd: number; requests: number; active_hours: number; sessions: number; switches: number; accounts: number; devices: number } }

const DAYS: [number, string][] = [[7, "7 kun"], [30, "30 kun"], [90, "90 kun"], [365, "1 yil"]];

function M(n: number) {
  return n >= 1e9 ? `${(n / 1e9).toFixed(2)} mlrd` : n >= 1e6 ? `${(n / 1e6).toFixed(1)} mln` : n >= 1e3 ? `${(n / 1e3).toFixed(1)} ming` : String(n);
}
const usd = (v: number) => `$${fmtNum(v, v < 10 ? 2 : 0)}`;
const short = (e: string) => (e.startsWith("uuid:") ? `${e.slice(5, 13)}…` : e);

/** Egasi 09.12: akkaunt almashish tarixi (qachon, qaysi qurilmada, qaysi akkauntdan qaysiga), akkaunt bo'yicha va umumiy statistika. */
export function AccountHistory() {
  const t = useT();
  const lang = useLang();
  const [days, setDays] = useState(30);
  const [acc, setAcc] = useState("");
  const [dev, setDev] = useState("");
  const stats = useQuery({ queryKey: ["aiu", "acc-stats", days], queryFn: async () => (await api.get<Stats>("aiusage/account-stats/", { params: { days } })).data });
  const hist = useQuery({
    queryKey: ["aiu", "acc-history", days, acc, dev],
    queryFn: async () => (await api.get<{ items: SpanRow[] }>("aiusage/account-history/", { params: { days, account: acc || undefined, device: dev || undefined } })).data.items,
  });
  const dt = (s: string | null) => (s ? new Date(s).toLocaleString(LOCALE[lang], { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "—");
  const dur = (min: number) => (min < 60 ? t("{n} daq", { n: min }) : min < 1440 ? t("{h} soat {m} daq", { h: Math.floor(min / 60), m: min % 60 }) : t("{d} kun {h} soat", { d: Math.floor(min / 1440), h: Math.floor((min % 1440) / 60) }));
  const T0 = stats.data?.total;
  const devices = Array.from(new Map((hist.data ?? []).map((s) => [s.device.id, s.device])).values());
  return (
    <section className="mb-6">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h2 className="mr-auto flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.12em] text-muted-foreground"><History className="size-3.5" />{t("Akkauntlar statistikasi va almashish tarixi")}</h2>
        <div className="inline-flex rounded-lg border bg-muted/40 p-0.5">
          {DAYS.map(([d, l]) => <button key={d} type="button" onClick={() => setDays(d)} className={cn("rounded-md px-2.5 py-1 text-xs", days === d ? "bg-background font-medium shadow-sm" : "text-muted-foreground hover:text-foreground")}>{t(l)}</button>)}
        </div>
      </div>
      <div className="mb-3 grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-6">
        {([["Ishlatilgan akkauntlar", T0 ? String(T0.accounts) : "…"], ["Qurilmalar", T0 ? String(T0.devices) : "…"], ["Almashishlar", T0 ? String(T0.switches) : "…"],
          ["Yangi token", T0 ? M(T0.new_tokens) : "…"], ["API narxi", T0 ? usd(T0.cost_usd) : "…"], ["Faol soatlar", T0 ? fmtNum(T0.active_hours) : "…"]] as const).map(([l, v]) => (
          <Card key={l} className="gap-0 p-3"><div className="text-[11px] text-muted-foreground">{t(l)}</div><div className="font-mono text-lg font-semibold">{v}</div></Card>
        ))}
      </div>
      <Card className="mb-3 gap-0 overflow-x-auto p-0">
        {!stats.data ? <Skeleton className="h-40" /> : (
          <table className="w-full min-w-[900px] text-sm">
            <thead><tr className="border-b text-left text-[11px] uppercase tracking-wide text-muted-foreground">
              {["Akkaunt", "Kimga berilgan / ishlatganlar", "Qurilma", "Faol (soat · kun)", "Akkauntda vaqt", "Almashish", "Sessiya", "Yangi token", "API narxi", "Bu hafta", "Oxirgi"].map((h, i) => <th key={h} className={cn("px-2 py-2 font-medium", i > 2 && "text-right")}>{t(h)}</th>)}
            </tr></thead>
            <tbody>
              {stats.data.accounts.map((r) => (
                <tr key={String(r.account.id)} className={cn("border-b last:border-0 hover:bg-muted/40", acc === String(r.account.id) && "bg-primary/5")}>
                  <td className="px-2 py-1.5"><button type="button" className="text-left font-medium hover:text-primary" onClick={() => setAcc(acc === String(r.account.id) ? "" : String(r.account.id ?? ""))}>{short(r.account.email) || t("noma'lum")}</button>
                    <div className="text-[11px] text-muted-foreground">{[r.account.plan, r.account.stage === "test" ? t("Sinovda") : r.account.stage === "closed" ? t("Yopilgan") : ""].filter(Boolean).join(" · ")}</div></td>
                  <td className="px-2 py-1.5 text-xs">{r.holder ? <span className="font-medium">{r.holder.full_name}</span> : <span className="text-muted-foreground">—</span>}
                    {r.users.filter((u) => u.id !== r.holder?.id).length > 0 && <div className="text-muted-foreground">{r.users.filter((u) => u.id !== r.holder?.id).map((u) => u.full_name).join(", ")}</div>}</td>
                  <td className="px-2 py-1.5 font-mono text-xs">{r.devices}</td>
                  <td className="px-2 py-1.5 text-right font-mono text-xs">{r.active_hours} · {r.active_days}</td>
                  <td className="px-2 py-1.5 text-right font-mono text-xs">{t("{h} soat", { h: fmtNum(r.span_hours, 1) })}</td>
                  <td className="px-2 py-1.5 text-right font-mono text-xs">{r.switches}</td>
                  <td className="px-2 py-1.5 text-right font-mono text-xs">{r.sessions}</td>
                  <td className="px-2 py-1.5 text-right font-mono text-xs">{M(r.new_tokens)}</td>
                  <td className="px-2 py-1.5 text-right font-mono text-xs">{usd(r.cost_usd)}</td>
                  <td className="px-2 py-1.5 text-right text-xs">{r.account.week_pct != null ? <span title={`${t("manba")}: ${r.account.limits_source} · ${dt(r.account.limits_at)}`}>{Math.round(r.account.week_pct)}%</span> : "—"}</td>
                  <td className="px-2 py-1.5 text-right text-xs text-muted-foreground">{dt(r.last_used)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
      <Card className="gap-0 p-0">
        <div className="flex flex-wrap items-center gap-2 border-b px-3 py-2">
          <ArrowRightLeft className="size-4 text-muted-foreground" />
          <span className="mr-auto text-sm font-medium">{t("Akkaunt almashish tarixi")}</span>
          {acc && <Badge variant="outline" className="cursor-pointer" onClick={() => setAcc("")}>{short(stats.data?.accounts.find((r) => String(r.account.id) === acc)?.account.email ?? "")} ✕</Badge>}
          <select value={dev} onChange={(e) => setDev(e.target.value)} className="h-8 rounded-md border bg-background px-2 text-xs" aria-label={t("Qurilma")}>
            <option value="">{t("Barcha qurilmalar")}</option>
            {devices.map((d) => <option key={d.id} value={d.id}>{d.hostname} / {d.os_user}</option>)}
          </select>
        </div>
        {!hist.data ? <Skeleton className="h-40" /> : !hist.data.length ? <p className="p-4 text-sm text-muted-foreground">{t("Bu davrda akkaunt tarixi yo'q — agent 1.4.0 o'rnatilgach qurilmaning o'tmishdagi almashishlari ham keladi.")}</p> : (
          <div className="max-h-[520px] overflow-auto"><table className="w-full min-w-[860px] text-sm">
            <thead className="sticky top-0 bg-card"><tr className="border-b text-left text-[11px] uppercase tracking-wide text-muted-foreground">
              {["Qachondan — qachongacha", "Qurilma / xodim", "Akkaunt", "Davomiylik", "Yangi token", "API narxi"].map((h, i) => <th key={h} className={cn("px-2 py-2 font-medium", i > 2 && "text-right")}>{t(h)}</th>)}
            </tr></thead>
            <tbody>
              {hist.data.map((s) => (
                <tr key={s.id} className="border-b last:border-0 hover:bg-muted/40">
                  <td className="whitespace-nowrap px-2 py-1.5 text-xs">{dt(s.start)} — {dt(s.end)}</td>
                  <td className="px-2 py-1.5 text-xs"><div className="font-medium">{s.device.hostname} <span className="text-muted-foreground">/ {s.device.os_user}</span></div>
                    <div className="text-muted-foreground">{s.owner?.full_name ?? t("egasi yo'q")}</div></td>
                  <td className="px-2 py-1.5 text-xs"><span className="font-medium">{short(s.account.email) || t("noma'lum")}</span>
                    {s.switched_from && <div className="text-muted-foreground">← {short(s.switched_from.email) || t("noma'lum")}</div>}</td>
                  <td className="px-2 py-1.5 text-right font-mono text-xs">{dur(s.minutes)}</td>
                  <td className="px-2 py-1.5 text-right font-mono text-xs">{M(s.new_tokens)}</td>
                  <td className="px-2 py-1.5 text-right font-mono text-xs">{usd(s.cost_usd)}</td>
                </tr>
              ))}
            </tbody>
          </table></div>
        )}
      </Card>
    </section>
  );
}
