"use client";

import { useQuery } from "@tanstack/react-query";
import { Apple, Blocks, CalendarClock, Circle, FolderGit2, MonitorSmartphone, Plug, Puzzle, Search, Server, Settings2, Sparkles, SquareTerminal, UserRound } from "lucide-react";
import { useMemo, useState } from "react";

import { EmptyState } from "@/components/common/page";
import { Badge } from "@/components/ui/badge";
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
interface PDevice { id: number; hostname: string; os_user: string; os: string; platform: string; model: string; agent_version: string; last_seen_at: string | null;
  owner: { full_name: string; email: string; telegram: string } | null; account: { email: string } | null; inventory: Inv; inventory_changed: Record<string, string>; inventory_at: string | null }
interface PSession { id: string; device: number; account: string | null; project: string; entrypoint: string; first_at: string; last_at: string; requests: number;
  new_tokens: number; cache_read: number; cost_usd: number; models: Record<string, number>; tools: Record<string, number> }
interface PAccount { id: number; email: string; plan?: string; org_type: string; rate_tier: string; usage_breakdown: { key: string; percent: number; of_limit: number }[] | null;
  limits: { pct?: number | null; pct_source?: string | null; resets_at?: string; known: boolean } }
interface Profile { devices: PDevice[]; sessions: PSession[]; accounts: PAccount[] }
export interface PersonRow { key: number | "none"; owner: { id: number; full_name: string; email: string; telegram: string } | null; devices: { id: number; hostname: string; online: boolean }[];
  accounts: string[]; live: number; sessions_7d: number; skills: number; plugins: number; mcp: number; scheduled: number; last_seen: string | null;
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
            <Tabs defaultValue="overview">
              <TabsList className="mb-3 flex h-auto flex-wrap">
                {[["overview", "Umumiy"], ["sessions", "Sessiyalar"], ["skills", "Skillar"], ["plugins", "Pluginlar"], ["mcp", "MCP"], ["tasks", "Vazifalar"], ["projects", "Loyihalar"]].map(([k, l]) => <TabsTrigger key={k} value={k} className="text-xs">{t(l)}</TabsTrigger>)}
              </TabsList>
              <TabsContent value="overview" className="grid gap-3">
                {devs.map((d) => {
                  const c = d.inventory?.claude ?? {};
                  const s = d.inventory?.settings ?? {};
                  return (
                    <Card key={d.id} className="gap-2 p-4">
                      <div className="flex items-center gap-2 font-medium">{d.platform === "mac" ? <Apple className="size-4" /> : <MonitorSmartphone className="size-4" />}{d.hostname}<span className="text-xs font-normal text-muted-foreground">/ {d.os_user} · {d.os}</span></div>
                      <div className="grid gap-x-6 sm:grid-cols-2">
                        <div>
                          <Kv k="Claude Code versiyasi" v={c.version} /><Kv k="Agent" v={d.agent_version && `v${d.agent_version}`} />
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
                {q.data.accounts.map((a) => (
                  <Card key={a.id} className="gap-2 p-4">
                    <div className="flex flex-wrap items-baseline justify-between gap-2"><span className="font-medium">{a.email}</span>
                      <span className="text-xs text-muted-foreground">{[a.org_type, a.rate_tier].filter(Boolean).join(" · ")}{a.limits.pct != null ? ` · ${t("bu hafta")} ${fmtNum(a.limits.pct, 1)}%` : ""}</span></div>
                    {a.usage_breakdown && <div className="flex flex-wrap gap-1.5">{a.usage_breakdown.filter((x) => x.percent).map((x) => <Badge key={x.key} variant="outline">{t(x.key)}: {fmtNum(x.percent)}% · {t("limitdan")} {fmtNum(x.of_limit)}%</Badge>)}</div>}
                  </Card>
                ))}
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
              <td className="px-4 py-3 text-xs">{p.devices.map((d) => <div key={d.id} className="flex items-center gap-1.5"><span className={cn("size-1.5 rounded-full", d.online ? "bg-success" : "bg-muted-foreground/40")} />{d.hostname}</div>)}</td>
              <td className="max-w-56 px-4 py-3 text-xs">{p.accounts.map((a) => <div key={a} className="truncate">{a}</div>)}</td>
              <td className="px-4 py-3">{p.live ? <Badge className="bg-success text-success-foreground">{p.live}</Badge> : <span className="text-muted-foreground">0</span>}</td>
              <td className="px-4 py-3 font-mono text-xs">{p.sessions_7d}</td>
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
