"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import {
  CheckCircle2, CircleAlert, FlaskConical, KeyRound, MapPinOff, OctagonPause, Play, RefreshCcwDot, RotateCcw, Search, ShieldCheck,
  Undo2, Users, Wrench,
} from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { toast } from "sonner";

import { EmptyState, StatCard } from "@/components/common/page";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { api, errorMessage } from "@/lib/api/client";
import { cn } from "@/lib/utils";

import { type BindReport, PrbcBinding } from "./prbc-binding";

type Key = "active" | "role" | "node" | "seat" | "mapping";
interface Row { id: number; name: string; position: string; node: string; telegram: string; issues: Key[]; fixed: Key[] }
interface Report {
  at?: string; error?: string; error_at?: string; rows?: Row[];
  counts?: { tp: number; active: number; ok: number; role: number; node: number; seat: number; mapping: number; fixed: number };
}
interface LogRow {
  id: number; at: string; source: string; prbc_user: number | null; name: string; action: string; ok: boolean; text: string;
  reversible: boolean; reverted_at: string | null; reverted_by: string; asker?: string;
}
type Mode = "off" | "approve" | "auto";
interface ApprovalReq {
  id: number; question: number; asker: string; status: string; actions: string[]; created_at: string; expires_at: string;
  decided_at: string | null; decided_by: string;
}
interface Rule { mode: Mode; per_hour: number; per_day: number; work_hours: boolean; groups: number[] }
interface Action {
  key: string; group: string; title: string; does: string; api: string; reversible: boolean; enabled: boolean;
  mode: Mode; rule: Rule; used_hour: number; used_day: number; blocked: string; modes?: Mode[];
}
interface Planned { key: string; title: string; does: string; api: string }
interface AccessData {
  access_bot: boolean; access_scan_minutes: number; scan_at: string | null; scan_requested: boolean;
  report: Report; ready: boolean; log: LogRow[]; actions: Action[]; planned: Planned[];
  paused: boolean; groups: { id: number; title: string }[]; requests?: ApprovalReq[];
  bind_bot: boolean; bind_strict_name: boolean; bind_report: BindReport;
}
interface CheckItem { id: number; name: string; position: string; telegram: string; checks: { key: Key; ok: boolean; value: string }[] }
interface GroupRow { id: number; title: string; node: string; node_id: number | null; base: string }
interface SimResult { kind: string; text: string; note?: string; planned: { key: string; title: string; need: string; enabled: boolean }[] }

const KEYS: Key[] = ["mapping", "seat", "role", "node"];
const dt = (v?: string | null) => (v ? format(new Date(v), "dd.MM.yyyy HH:mm") : "—");

/** section: "access" — /prbc/access (ruxsatlar, tekshiruv, bog'lash); "actions" — Sozlamalar → Avtomatik amallar (U2). */
export function PrbcAccess({ section = "access" }: { section?: "access" | "actions" }) {
  const t = useTranslations("prbcAccess");
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["prbc", "access"], queryFn: async () => (await api.get<AccessData>("prbc/access/")).data,
    refetchInterval: (query) => (query.state.data?.scan_requested ? 4_000 : 30_000),
  });
  const refresh = () => qc.invalidateQueries({ queryKey: ["prbc", "access"] });
  const save = useMutation({
    mutationFn: (v: Record<string, unknown>) => api.patch("prbc/access/", v),
    onSuccess: () => { toast.success(t("saved")); refresh(); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const scan = useMutation({
    mutationFn: () => api.post("prbc/access/scan/"),
    onSuccess: () => { toast.success(t("scanQueued")); refresh(); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const revert = useMutation({
    mutationFn: async (id: number) => (await api.post<{ detail: string }>(`prbc/access/log/${id}/revert/`)).data,
    onSuccess: (r) => { toast.success(r.detail); refresh(); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const [only, setOnly] = useState<Key | "">("");
  const [minutes, setMinutes] = useState<string | null>(null);

  if (q.isPending) return <Skeleton className="h-96 rounded-xl" />;
  if (!q.data) return <EmptyState icon={CircleAlert} title={t("loadError")} />;
  const d = q.data;
  const rep = d.report || {};
  const c = rep.counts;
  const rows = (rep.rows ?? []).filter((r) => !only || r.issues.includes(only));

  if (section === "actions") return (
    <div className="space-y-5">
      <ActionsCard d={d} busy={save.isPending} onSave={(v) => save.mutate(v)} />
      <Simulator ready={d.ready} />
    </div>
  );

  return (
    <div className="space-y-5">
      <Card className="flex-row flex-wrap items-center justify-between gap-2 p-4 text-sm">
        <span className="flex items-center gap-2"><Wrench className="size-4" />{t("actionsMoved")}</span>
        <Link href="/settings?s=actions" className="font-medium text-primary hover:underline">{t("actionsOpen")}</Link>
      </Card>
      <Card className="gap-4 p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="font-semibold">{t("howTitle")}</div>
            <p className="mt-1 max-w-3xl text-sm text-muted-foreground">{t("how")}</p>
          </div>
          <Button variant="outline" onClick={() => scan.mutate()} disabled={scan.isPending || d.scan_requested || !d.ready}>
            <RefreshCcwDot className={cn("size-4", d.scan_requested && "animate-spin")} />{t("scanNow")}
          </Button>
        </div>
        <div className="grid gap-4 md:grid-cols-2">
          <label className="flex items-start gap-3 rounded-lg border p-3">
            <Switch checked={d.access_bot} onCheckedChange={(v) => save.mutate({ access_bot: v })} />
            <span><span className="block text-sm font-medium">{t("bot")}</span><span className="text-xs text-muted-foreground">{t("botHint")}</span></span>
          </label>
          <div className="rounded-lg border p-3">
            <Label className="text-sm font-medium">{t("every")}</Label>
            <div className="mt-2 flex gap-2">
              <Input type="number" min={0} max={1440} className="w-28" value={minutes ?? String(d.access_scan_minutes)}
                onChange={(e) => setMinutes(e.target.value)} />
              <Button variant="secondary" disabled={minutes === null || save.isPending}
                onClick={() => { save.mutate({ access_scan_minutes: Number(minutes || 0) }); setMinutes(null); }}>{t("save")}</Button>
            </div>
            <p className="mt-1 text-xs text-muted-foreground">{t("everyHint")}</p>
          </div>
        </div>
      </Card>

      <PrbcBinding ready={d.ready} bot={d.bind_bot} strict={d.bind_strict_name} report={d.bind_report || {}}
        onSave={(v) => save.mutate(v)} />

      <div className="text-sm text-muted-foreground">{t("lastScan")}: {dt(rep.at)} · {t("checkOnly")}</div>
      {rep.error && (
        <Card className="flex-row items-center gap-2 border-destructive/30 bg-destructive/5 p-3 text-sm text-destructive">
          <CircleAlert className="size-4" />{t("scanError", { at: dt(rep.error_at) })}: {rep.error}
        </Card>
      )}
      {c && (
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <StatCard label={t("cActive")} value={c.active} icon={ShieldCheck} hint={t("cTp", { n: c.tp })} />
          <StatCard label={t("cOk")} value={c.ok} icon={CheckCircle2} tone="success" />
          <StatCard label={t("cMapping")} value={c.mapping} icon={MapPinOff} tone={c.mapping ? "warning" : "default"} hint={t("cMappingHint")} />
          <StatCard label={t("cSeat")} value={c.seat} icon={KeyRound} tone={c.seat ? "danger" : "default"} />
        </div>
      )}

      <Card className="gap-3 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="font-semibold">{t("problems")}</div>
          <div className="flex flex-wrap gap-1.5">
            {(["", ...KEYS] as (Key | "")[]).map((k) => (
              <button key={k || "all"} onClick={() => setOnly(k)}
                className={cn("rounded-full border px-3 py-1 text-xs font-medium",
                  only === k ? "border-primary bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground")}>
                {k ? t(`k_${k}`) : t("all")}{k && c ? ` · ${c[k]}` : ""}
              </button>
            ))}
          </div>
        </div>
        {rows.length === 0 ? <EmptyState icon={CheckCircle2} title={t("noProblems")} /> : (
          <div className="max-h-[480px] overflow-auto">
            <Table>
              <TableHeader><TableRow>
                <TableHead>{t("person")}</TableHead><TableHead>{t("node")}</TableHead><TableHead>{t("missing")}</TableHead>
              </TableRow></TableHeader>
              <TableBody>
                {rows.map((r) => (
                  <TableRow key={r.id}>
                    <TableCell>
                      <div className="font-medium">{r.name}</div>
                      <div className="text-xs text-muted-foreground">{r.telegram ? `@${r.telegram} · ` : ""}PRBC #{r.id}</div>
                    </TableCell>
                    <TableCell className="text-sm">{r.node || "—"}</TableCell>
                    <TableCell><div className="flex flex-wrap gap-1">
                      {r.issues.map((k) => <Badge key={k} variant="outline" className="border-destructive/40 text-destructive">{t(`k_${k}`)}</Badge>)}
                    </div></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
        <p className="text-xs text-muted-foreground">{t("mappingNote")}</p>
      </Card>

      <GroupNodes ready={d.ready} />

      <Card className="gap-3 p-5">
        <div>
          <div className="font-semibold">{t("logTitle")}</div>
          <p className="text-sm text-muted-foreground">{t("logHint")}</p>
        </div>
        {d.log.length === 0 ? <EmptyState icon={Search} title={t("logEmpty")} /> : (
          <div className="max-h-[560px] overflow-auto">
            <Table>
              <TableHeader><TableRow>
                <TableHead>{t("when")}</TableHead><TableHead>{t("source")}</TableHead><TableHead>{t("person")}</TableHead>
                <TableHead>{t("action")}</TableHead><TableHead>{t("result")}</TableHead><TableHead />
              </TableRow></TableHeader>
              <TableBody>
                {d.log.map((x) => (
                  <TableRow key={x.id} className={cn(x.reverted_at && "opacity-60")}>
                    <TableCell className="whitespace-nowrap text-xs">{dt(x.at)}</TableCell>
                    <TableCell><Badge variant="secondary">{t.has(`src_${x.source}`) ? t(`src_${x.source}`) : x.source}</Badge></TableCell>
                    <TableCell className="text-sm">
                      {x.name || "—"}
                      {x.asker && <div className="text-xs text-muted-foreground">{t("asker")}: {x.asker}</div>}
                    </TableCell>
                    <TableCell className="text-sm">{t.has(`a_${x.action}`) ? t(`a_${x.action}`) : x.action}</TableCell>
                    <TableCell className={cn("text-sm", x.ok ? "text-foreground" : "text-destructive")}>
                      {x.ok ? "✅" : "⚠️"} {x.text}
                      {x.reverted_at && <div className="text-xs text-muted-foreground">{t("reverted", { at: dt(x.reverted_at), by: x.reverted_by || "—" })}</div>}
                    </TableCell>
                    <TableCell>
                      {x.reversible && (
                        <Button size="sm" variant="outline" disabled={revert.isPending}
                          onClick={() => { if (window.confirm(t("revertConfirm"))) revert.mutate(x.id); }}>
                          <RotateCcw className="size-3.5" />{t("revert")}
                        </Button>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </Card>
    </div>
  );
}

const MODES: Mode[] = ["off", "approve", "auto"];

/** Bitta amal: 3 rejim (o'chiq / tasdiq bilan / avtomatik), bajarilgan soni, hozirgi cheklov va cheklovlar formasi. */
/** Avtomatik amallar: 3 rejim (o'chiq / tasdiq bilan / avtomatik), hammasini to'xtatish, «Tasdiq bilan» so'rovlari. */
function ActionsCard({ d, busy, onSave }: { d: AccessData; busy: boolean; onSave: (v: Record<string, unknown>) => void }) {
  const t = useTranslations("prbcAccess");
  return (
    <Card className="gap-3 p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2 font-semibold"><Wrench className="size-4" />{t("actionsTitle")}</div>
          <p className="mt-1 max-w-3xl text-sm text-muted-foreground">{t("actionsHint")}</p>
        </div>
        <Button variant={d.paused ? "default" : "destructive"} disabled={busy}
          onClick={() => { if (d.paused || window.confirm(t("pauseConfirm"))) onSave({ actions_paused: !d.paused }); }}>
          {d.paused ? <Play className="size-4" /> : <OctagonPause className="size-4" />}{d.paused ? t("resumeAll") : t("pauseAll")}
        </Button>
      </div>
      {d.paused && (
        <div className="flex items-start gap-2 rounded-lg border border-destructive/40 bg-destructive/5 p-3 text-sm text-destructive">
          <OctagonPause className="mt-0.5 size-4 shrink-0" />{t("pausedBanner")}
        </div>
      )}
      {(["outlet", "module", "request", "route", "binding", "protarget"] as const).map((g) => (
        <div key={g} className="space-y-2">
          <div className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{t(`grp_${g}`)}</div>
          {d.actions.filter((a) => a.group === g).map((a) => (
            <ActionRow key={a.key} a={a} groups={d.groups ?? []} busy={busy}
              onSave={(rule) => onSave({ action_rules: { [a.key]: rule } })} />
          ))}
        </div>
      ))}
      {d.planned.length > 0 && (
        <div className="rounded-lg border border-dashed p-3">
          <div className="text-sm font-medium">{t("plannedTitle")}</div>
          <ul className="mt-1 space-y-1 text-xs text-muted-foreground">
            {d.planned.map((p) => <li key={p.key}><span className="font-medium text-foreground">{p.title}</span> — {p.does}</li>)}
          </ul>
        </div>
      )}
      <p className="text-xs text-muted-foreground">{t("approveNote")}</p>
      {(d.requests ?? []).length > 0 && (
        <div className="space-y-2 rounded-lg border p-3">
          <div className="text-sm font-medium">{t("reqTitle")}</div>
          <p className="text-xs text-muted-foreground">{t("reqHint")}</p>
          <div className="max-h-72 overflow-auto">
            <Table>
              <TableHeader><TableRow>
                <TableHead>{t("when")}</TableHead><TableHead>{t("asker")}</TableHead><TableHead>{t("action")}</TableHead>
                <TableHead>{t("result")}</TableHead>
              </TableRow></TableHeader>
              <TableBody>
                {(d.requests ?? []).map((r) => (
                  <TableRow key={r.id}>
                    <TableCell className="whitespace-nowrap text-xs">{dt(r.created_at)}</TableCell>
                    <TableCell className="text-xs">{r.asker || `#${r.question}`}</TableCell>
                    <TableCell className="text-xs">{r.actions.join(", ")}</TableCell>
                    <TableCell className="text-xs">
                      <Badge variant="outline" className={cn(r.status === "done" && "border-success/40 text-success",
                        r.status === "pending" && "border-warning/50 text-warning",
                        ["failed", "rejected"].includes(r.status) && "border-destructive/40 text-destructive")}>
                        {t.has(`req_${r.status}`) ? t(`req_${r.status}`) : r.status}
                      </Badge>
                      {r.decided_by && <span className="ml-1 text-muted-foreground">{r.decided_by}</span>}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </div>
      )}
    </Card>
  );
}

function ActionRow({ a, groups, busy, onSave }: {
  a: Action; groups: { id: number; title: string }[]; busy: boolean; onSave: (rule: Partial<Rule>) => void;
}) {
  const t = useTranslations("prbcAccess");
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState<Rule>(a.rule);
  const r = a.rule;
  const lim = (n: number) => (n ? String(n) : t("unlimited"));
  return (
    <div className={cn("rounded-lg border p-3", a.mode === "auto" && "border-success/40 bg-success/5",
      a.mode === "approve" && "border-warning/40 bg-warning/5")}>
      <div className="flex flex-wrap items-start gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2 text-sm font-medium">
            {a.title}
            {a.reversible && <Badge variant="secondary"><Undo2 className="size-3" />{t("reversible")}</Badge>}
          </div>
          <div className="mt-0.5 text-xs text-muted-foreground">{a.does}</div>
          <code className="mt-1 block break-all text-[11px] text-muted-foreground/80">{a.api}</code>
        </div>
        <div role="radiogroup" aria-label={a.title} className="inline-flex shrink-0 rounded-lg border bg-muted/40 p-0.5">
          {(a.modes ?? MODES).map((m) => (
            <button key={m} type="button" role="radio" aria-checked={a.mode === m} disabled={busy}
              onClick={() => a.mode !== m && onSave({ mode: m })}
              className={cn("rounded-md px-2.5 py-1 text-xs font-medium transition-colors",
                a.mode === m ? (m === "auto" ? "bg-success text-white" : m === "approve"
                  ? "bg-warning text-white" : "bg-background text-foreground shadow-xs")
                  : "text-muted-foreground hover:text-foreground")}>
              {t(`mode_${m}`)}
            </button>
          ))}
        </div>
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
        <span>{t("usedHD", { h: a.used_hour, d: a.used_day })}</span>
        <span>{t("ruleSummary", { h: lim(r.per_hour), d: lim(r.per_day) })}</span>
        {r.work_hours && <span>{t("workHoursOnly")}</span>}
        {r.groups.length > 0 && <span>{t("groupsOnly", { n: r.groups.length })}</span>}
        {a.blocked && <Badge variant="outline" className="border-warning/50 text-warning">{t("blockedNow", { why: a.blocked })}</Badge>}
        <button type="button" className="font-medium text-primary hover:underline"
          onClick={() => { setForm(a.rule); setOpen(!open); }}>{open ? t("limitsHide") : t("limits")}</button>
      </div>
      {open && (
        <div className="mt-3 grid gap-3 rounded-md border bg-background p-3 sm:grid-cols-2">
          <div>
            <Label className="text-xs">{t("perHour")}</Label>
            <Input type="number" min={0} max={1000} className="mt-1 h-8 w-28" value={form.per_hour}
              onChange={(e) => setForm({ ...form, per_hour: Number(e.target.value || 0) })} />
          </div>
          <div>
            <Label className="text-xs">{t("perDay")}</Label>
            <Input type="number" min={0} max={1000} className="mt-1 h-8 w-28" value={form.per_day}
              onChange={(e) => setForm({ ...form, per_day: Number(e.target.value || 0) })} />
          </div>
          <label className="flex items-center gap-2 text-xs sm:col-span-2">
            <Switch checked={form.work_hours} onCheckedChange={(v) => setForm({ ...form, work_hours: v })} />{t("workHours")}
          </label>
          {groups.length > 0 && (
            <div className="sm:col-span-2">
              <div className="text-xs">{t("groupsLabel")}</div>
              <div className="mt-1 flex max-h-40 flex-wrap gap-1.5 overflow-auto">
                {groups.map((g) => {
                  const on = form.groups.includes(g.id);
                  return (
                    <button key={g.id} type="button" aria-pressed={on}
                      onClick={() => setForm({ ...form, groups: on ? form.groups.filter((x) => x !== g.id) : [...form.groups, g.id] })}
                      className={cn("rounded-full border px-2.5 py-0.5 text-[11px]",
                        on ? "border-primary bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground")}>
                      {g.title}
                    </button>
                  );
                })}
              </div>
            </div>
          )}
          <div className="sm:col-span-2">
            <Button size="sm" disabled={busy} onClick={() => { onSave({ per_hour: form.per_hour, per_day: form.per_day,
              work_hours: form.work_hours, groups: form.groups }); setOpen(false); }}>{t("saveRule")}</Button>
          </div>
        </div>
      )}
    </div>
  );
}

function Simulator({ ready }: { ready: boolean }) {
  const t = useTranslations("prbcAccess");
  const [text, setText] = useState("");
  const [items, setItems] = useState<CheckItem[] | null>(null);
  const [pick, setPick] = useState<CheckItem | null>(null);
  const [question, setQuestion] = useState("");
  const [group, setGroup] = useState("");
  const [mod, setMod] = useState<"outlet" | "task" | "chat">("outlet");
  const [res, setRes] = useState<SimResult | null>(null);
  const groups = useQuery({
    queryKey: ["prbc", "access-groups"], enabled: ready, retry: false,
    queryFn: async () => (await api.get<GroupRow[]>("prbc/access/groups/")).data,
  });
  const find = useMutation({
    mutationFn: async () => (await api.get<{ items: CheckItem[] }>("prbc/access/check/", { params: { q: text } })).data,
    onSuccess: (r) => { setItems(r.items); setPick(null); setRes(null); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const sim = useMutation({
    mutationFn: async () => (await api.post<SimResult>("prbc/access/simulate/", { user_id: pick?.id, text: question, group, mod })).data,
    onSuccess: setRes,
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <Card className="gap-3 p-5">
      <div>
        <div className="flex items-center gap-2 font-semibold"><FlaskConical className="size-4" />{t("simTitle")}</div>
        <p className="text-sm text-muted-foreground">{t("simHint")}</p>
      </div>
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (text.trim().length >= 3) find.mutate(); }}>
        <Input value={text} onChange={(e) => setText(e.target.value)} placeholder={t("checkPh")} className="max-w-md" />
        <Button type="submit" disabled={find.isPending || text.trim().length < 3}><Search className="size-4" />{t("check")}</Button>
      </form>
      {items && items.length === 0 && <p className="text-sm text-muted-foreground">{t("notFound")}</p>}
      {items && items.map((u) => (
        <div key={u.id} className={cn("rounded-lg border p-3", pick?.id === u.id && "border-primary")}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="font-medium">{u.name} <span className="text-xs font-normal text-muted-foreground">{u.position}{u.telegram ? ` · @${u.telegram}` : ""} · PRBC #{u.id}</span></div>
            <Button size="sm" variant={pick?.id === u.id ? "default" : "outline"} onClick={() => { setPick(u); setRes(null); }}>
              <FlaskConical className="size-3.5" />{t("simPick")}
            </Button>
          </div>
          <div className="mt-2 grid gap-1 text-sm sm:grid-cols-2">
            {u.checks.map((ch) => (
              <div key={ch.key} className={cn(ch.ok ? "text-foreground" : ch.key === "node" ? "text-warning" : "text-destructive")}>
                {ch.ok ? "✅" : ch.key === "node" ? "⚠️" : "❌"} {t(`k_${ch.key}`)}{ch.value ? `: ${ch.value}` : ""}
              </div>
            ))}
          </div>
        </div>
      ))}
      {pick && (
        <div className="space-y-2 rounded-lg border bg-muted/30 p-3">
          <div className="flex flex-wrap gap-1.5">
            {(["outlet", "task", "chat"] as const).map((m) => (
              <button key={m} type="button" onClick={() => { setMod(m); setRes(null); }}
                className={cn("rounded-full border px-3 py-1 text-xs font-medium",
                  mod === m ? "border-primary bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground")}>
                {t(`sim_${m}`)}
              </button>
            ))}
          </div>
          <div className="grid gap-2 md:grid-cols-2">
            <div>
              <Label className="text-xs">{t("simQuestion")}</Label>
              <Textarea rows={3} value={question} onChange={(e) => setQuestion(e.target.value)} placeholder={t("simQuestionPh")} />
            </div>
            <div>
              <Label className="text-xs">{t("simGroup")}</Label>
              <Select value={group || "_none"} onValueChange={(v) => setGroup(v === "_none" ? "" : v)}>
                <SelectTrigger><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="_none">{t("simNoGroup")}</SelectItem>
                  {(groups.data ?? []).map((g) => <SelectItem key={g.id} value={g.title}>{g.title}{g.node ? ` → ${g.node}` : ""}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
          </div>
          <Button onClick={() => sim.mutate()} disabled={sim.isPending}><FlaskConical className="size-4" />{t("simRun", { name: pick.name })}</Button>
          {res && (
            <div className="space-y-2">
              <Badge variant="outline">{t(`kind_${res.kind}`)}</Badge>
              <pre className="whitespace-pre-wrap rounded-md border bg-card p-3 text-sm">{res.text}</pre>
              {res.planned.length > 0 && (
                <div className="text-sm">
                  <div className="font-medium">{t("simPlanned")}</div>
                  {res.planned.map((p) => (
                    <div key={p.key} className="flex flex-wrap items-center gap-2">
                      <Badge variant="outline" className={p.enabled ? "border-success/40 text-success" : "text-muted-foreground"}>
                        {p.enabled ? t("simWould") : t("simOff")}
                      </Badge>
                      {p.title}: {p.need}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </Card>
  );
}

function GroupNodes({ ready }: { ready: boolean }) {
  const t = useTranslations("prbcAccess");
  const q = useQuery({
    queryKey: ["prbc", "access-groups"], enabled: ready, retry: false,
    queryFn: async () => (await api.get<GroupRow[]>("prbc/access/groups/")).data,
  });
  return (
    <Card className="gap-3 p-5">
      <div>
        <div className="flex items-center gap-2 font-semibold"><Users className="size-4" />{t("groupsTitle")}</div>
        <p className="text-sm text-muted-foreground">{t("groupsHint")}</p>
      </div>
      {q.isPending ? <Skeleton className="h-24" /> : (
        <div className="max-h-[360px] overflow-auto">
          <Table>
            <TableHeader><TableRow><TableHead>{t("group")}</TableHead><TableHead>{t("prbcNode")}</TableHead><TableHead>{t("base")}</TableHead></TableRow></TableHeader>
            <TableBody>
              {(q.data ?? []).map((g) => (
                <TableRow key={g.id}>
                  <TableCell className="text-sm">{g.title}</TableCell>
                  <TableCell className={cn("text-sm", !g.node && "text-muted-foreground")}>{g.node || t("noNode")}</TableCell>
                  <TableCell className="text-sm">{g.base || "—"}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </Card>
  );
}
