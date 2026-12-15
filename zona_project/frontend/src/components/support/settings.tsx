"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, History, Link2, LogOut, Plus, Save, Search, Send, ShieldCheck, Trash2, Wifi } from "lucide-react";
import { useState } from "react";

import { ConfirmDialog, FormRow } from "@/components/qrdrive/common";
import { HrLeftBadge, HrLink, useHrCards, useHrLabels, type HrLabels } from "@/components/settings/hr-link";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";

import { supportApi, SYS_CATEGORIES, type HistoryJob, type Mode, type SupportBot, type SupportGroup, type StaffRow, type SupportSettings, type TgUserInfo } from "./api";
import { DataTable, type Column } from "./data-table";
import { fmtDate, ModeBadge, SearchPicker, Segmented, useSupportGroups, useSupportMutation } from "./common";
import { useSt, type SKey, type ST } from "./i18n";
import { SettingRow } from "./shell";
import { TasksPanel } from "./tasks-panel";

import { NoticesEditor } from "./notices-editor";
import { TagsEditor } from "./tags-editor";

const MODES: Mode[] = ["collect", "shadow", "live", "off"];

/** Sozlamalar markazi (U2, /settings?s=…) → Support bo'limlari: botlar, guruhlar, javob berish, rasmlar, tarix, vazifalar,
 *  xodimlar, umumiy (faqat administrator). Eski /support/settings?tab=… shu yerga yo'naltiriladi. */
export function SupportSettingsSection({ tab }: { tab: string }) {
  const t = useSt();
  return (
    <>
      {tab === "bots" && <BotsSection t={t} />}
      {tab === "groups" && <GroupsSection t={t} />}
      {tab === "answering" && <div className="grid gap-6"><SettingsForm t={t} part="answering" /><NoticesEditor t={t} /><TagsEditor t={t} /></div>}
      {tab === "images" && <SettingsForm t={t} part="images" />}
      {tab === "history" && <HistorySection t={t} />}
      {tab === "tasks" && <TasksPanel t={t} />}
      {tab === "people" && <div className="grid gap-6"><TgUsersSection t={t} /><StaffSection t={t} /></div>}
      {tab === "general" && <SettingsForm t={t} part="general" />}
    </>
  );
}

/** Markazdagi alohida bo'limlar: «AI va limitlar» (bot AI javoblari), «Mas'ullar» (toifa egalari, zaxira), «Ish vaqti». */
export function SupportSettingsForm({ part }: { part: "ai" | "owners" | "hours" }) {
  const t = useSt();
  return <SettingsForm t={t} part={part} />;
}

/* ---------------------------------------------------------------- botlar */
function BotsSection({ t }: { t: ST }) {
  const bots = useQuery({ queryKey: ["support", "bots"], queryFn: supportApi.bots });
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState("Support bot");
  const [token, setToken] = useState("");
  const create = useSupportMutation(() => supportApi.createBot({ name, token, mode: "shadow", enabled: true }), t("saved"));
  return (
    <section>
      <div className="mb-3 flex items-start gap-3">
        <p className="flex-1 text-xs text-muted-foreground">{t("privacyWarn")}</p>
        <Button size="sm" onClick={() => setAdding(!adding)}><Plus className="size-4" />{t("addBot")}</Button>
      </div>
      {adding && (
        <Card className="mb-3 gap-3 p-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <FormRow label={t("botName")}><Input value={name} onChange={(e) => setName(e.target.value)} /></FormRow>
            <FormRow label={t("token")} hint={t("tokenHint")}>
              <Input value={token} onChange={(e) => setToken(e.target.value)} type="password" autoComplete="off" placeholder="123456:ABC…" />
            </FormRow>
          </div>
          <Button className="justify-self-start" disabled={!token.includes(":") || create.isPending}
            onClick={() => create.mutate(undefined, { onSuccess: () => { setAdding(false); setToken(""); } })}>
            <Save className="size-4" />{t("save")}
          </Button>
        </Card>
      )}
      {bots.isLoading && <Skeleton className="h-32" />}
      <div className="grid gap-3">{bots.data?.map((b) => <BotCard key={`${b.id}-${b.updated_at}`} b={b} t={t} />)}</div>
    </section>
  );
}

function BotCard({ b, t }: { b: SupportBot; t: ST }) {
  const [f, setF] = useState({ name: b.name, mode: b.mode, enabled: b.enabled, admin_chat_id: b.admin_chat_id ? String(b.admin_chat_id) : "", welcome: b.welcome, token: "" });
  const [confirm, setConfirm] = useState(false);
  const save = useSupportMutation(() => supportApi.updateBot(b.id, {
    name: f.name, mode: f.mode, enabled: f.enabled, welcome: f.welcome,
    admin_chat_id: f.admin_chat_id.trim() ? Number(f.admin_chat_id) : null, ...(f.token ? { token: f.token } : {}),
  }), t("saved"));
  const check = useSupportMutation(() => supportApi.checkBot(b.id), (r) => (r.ok ? t("checkOk", { u: r.username ?? "" }) : r.error ?? ""));
  const remove = useSupportMutation(() => supportApi.deleteBot(b.id));

  return (
    <Card className="gap-3 p-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className={`size-2.5 rounded-full ${b.enabled && !b.last_error ? "bg-success" : "bg-warning"}`} />
        <span className="font-semibold">{b.name}</span>
        {b.username && <a className="text-sm text-primary hover:underline" href={`https://t.me/${b.username}`} target="_blank" rel="noreferrer">@{b.username}</a>}
        <ModeBadge mode={b.mode} t={t} />
        <span className="font-mono text-xs text-muted-foreground">{b.token_masked}</span>
        <span className="text-xs text-muted-foreground">· {t("groups")}: {b.groups_count}</span>
        {b.last_ok_at && <span className="text-xs text-muted-foreground">· {t("lastOk")}: {fmtDate(b.last_ok_at)}</span>}
      </div>
      {b.last_error && <p className="rounded-md bg-warning/10 p-2 text-xs text-warning">{b.last_error}</p>}
      <div className="grid gap-3 sm:grid-cols-2">
        <FormRow label={t("botName")}><Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></FormRow>
        <FormRow label={t("mode")} hint={`${t("modeHint2")} ${t("modeHint")}`}>
          <Segmented size="sm" value={f.mode} onChange={(v) => setF({ ...f, mode: v as Mode })} className="w-full"
            options={MODES.map((m) => ({ value: m, label: t(`mode_${m}`) }))} />
        </FormRow>
        <FormRow label={t("adminChat")} hint={t("adminChatHint")}>
          <Input value={f.admin_chat_id} onChange={(e) => setF({ ...f, admin_chat_id: e.target.value.replace(/[^\d-]/g, "") })} />
        </FormRow>
        <FormRow label={t("newToken")} hint={t("tokenHint")}>
          <Input value={f.token} onChange={(e) => setF({ ...f, token: e.target.value })} type="password" autoComplete="off" />
        </FormRow>
      </div>
      <FormRow label={t("welcome")}><Textarea rows={2} value={f.welcome} onChange={(e) => setF({ ...f, welcome: e.target.value })} /></FormRow>
      <label className="flex items-center gap-2 text-sm"><Switch checked={f.enabled} onCheckedChange={(v) => setF({ ...f, enabled: v })} />{t("enabled")}</label>
      <div className="flex flex-wrap gap-2">
        <Button disabled={save.isPending} onClick={() => save.mutate(undefined)}><Save className="size-4" />{t("save")}</Button>
        <Button variant="outline" disabled={check.isPending} onClick={() => check.mutate(undefined)}><Wifi className="size-4" />{t("check")}</Button>
        <Button variant="ghost" className="text-destructive" onClick={() => setConfirm(true)}><Trash2 className="size-4" />{t("delete")}</Button>
      </div>
      <ConfirmDialog open={confirm} onOpenChange={setConfirm} title={t("areYouSure")} description={t("deleteBotConfirm")}
        confirmLabel={t("delete")} destructive pending={remove.isPending}
        onConfirm={() => remove.mutate(undefined, { onSuccess: () => setConfirm(false) })} />
    </Card>
  );
}

/* ---------------------------------------------------------------- guruhlar */
function GroupsSection({ t }: { t: ST }) {
  const groups = useSupportGroups({ poll: true });
  const upd = useSupportMutation(({ id, ...body }: { id: number } & Partial<SupportGroup>) => supportApi.updateGroup(id, body), t("saved"));
  const [target, setTarget] = useState("");
  const bulk = useSupportMutation(() => supportApi.groupsRedirect({ target: Number(target), not_admin: true }), (r) => t("rdBulkDone", { n: r.done }));
  const all = groups.data ?? [];
  const list = all.filter((g) => g.is_active);  // bot chiqarilgan guruhlar — arxivda (pastda), ro'yxatda emas
  const archived = all.filter((g) => !g.is_active);
  const [showArchive, setShowArchive] = useState(false);
  const leave = useSupportMutation((id: number) => supportApi.leaveGroup(id), t("grpLeft"));
  const nameOf = (id: number | null) => all.find((x) => x.id === id)?.title ?? "";
  return (
    <section className="grid gap-3">
      <p className="text-xs text-muted-foreground">{t("groupsHint")}</p>
      {list.length > 1 && (
        <Card className="gap-2 p-4">
          <div className="text-sm font-semibold">{t("rdTitle")}</div>
          <p className="text-xs text-muted-foreground">{t("rdHint")}</p>
          <div className="flex flex-wrap items-center gap-2">
            <select className="h-9 min-w-56 rounded-md border bg-background px-2 text-sm" value={target} onChange={(e) => setTarget(e.target.value)}
              aria-label={t("rdTarget")}>
              <option value="">{t("rdTarget")}</option>
              {list.filter((g) => g.is_admin && !g.redirect_to).map((g) => <option key={g.id} value={g.id}>{g.title || g.chat_id}</option>)}
            </select>
            <Button size="sm" disabled={!target || bulk.isPending}
              onClick={() => window.confirm(t("rdBulkConfirm", { n: list.filter((g) => !g.is_admin && g.is_active && String(g.id) !== target).length, to: nameOf(Number(target)) })) && bulk.mutate(undefined)}>
              {t("rdBulk")}
            </Button>
          </div>
        </Card>
      )}
      {groups.isLoading && <Skeleton className="h-32" />}
      {groups.data && list.length === 0 && <p className="text-sm text-muted-foreground">{t("empty")}</p>}
      {groups.data && list.length > 0 && (
        <div className="overflow-x-auto rounded-xl border bg-card shadow-xs">
          <table className="w-full min-w-[760px] text-sm">
            <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
              <tr>
                <th className="px-3 py-2 font-medium">{t("grpCol")}</th>
                <th className="px-2 py-2 text-right font-medium">{t("q7")}</th>
                <th className="px-2 py-2 font-medium">{t("grpMode")}</th>
                <th className="px-2 py-2 text-center font-medium" title={t("grpAnalyticsHint")}>{t("grpAnalytics")}</th>
                <th className="px-2 py-2 text-center font-medium" title={t("grpTasksHint")}>{t("grpTasks")}</th>
                <th className="px-2 py-2 font-medium">{t("rdOld")}</th>
                <th className="w-8" />
              </tr>
            </thead>
            <tbody>
              {list.map((g) => <GroupRow key={g.id} g={g} list={list} t={t}
                onSave={(body) => upd.mutate({ id: g.id, ...body })} pending={upd.isPending || leave.isPending}
                onLeave={() => window.confirm(t("grpLeaveConfirm", { name: g.title || String(g.chat_id) })) && leave.mutate(g.id)} />)}
            </tbody>
          </table>
        </div>
      )}
      {archived.length > 0 && (
        <div className="rounded-xl border bg-card p-3 text-sm shadow-xs">
          <button type="button" className="flex w-full items-center justify-between gap-2 text-left" aria-expanded={showArchive}
            onClick={() => setShowArchive(!showArchive)}>
            <span className="font-medium">{t("grpArchive", { n: archived.length })}</span>
            <ChevronDown className={cn("size-4 transition-transform", showArchive && "rotate-180")} />
          </button>
          <p className="mt-1 text-xs text-muted-foreground">{t("grpArchiveHint")}</p>
          {showArchive && (
            <ul className="mt-2 grid gap-1">
              {archived.map((g) => (
                <li key={g.id} className="flex flex-wrap items-center justify-between gap-2 rounded-md bg-muted/40 px-2 py-1.5 text-xs">
                  <span className="truncate font-medium" title={g.title}>{g.title || g.chat_id}</span>
                  <span className="text-muted-foreground">{g.last_message_at ? fmtDate(g.last_message_at) : "—"}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}

/** Guruhlar jadvalining bitta qatori; havola va yo'naltirish tafsiloti — ochiladigan qatorda. */
function GroupRow({ g, list, t, onSave, pending, onLeave }: {
  g: SupportGroup; list: SupportGroup[]; t: ST; onSave: (b: Partial<SupportGroup>) => void; pending: boolean; onLeave: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [rdOpen, setRdOpen] = useState(false);
  const targets = list.filter((x) => x.id !== g.id && !x.redirect_to);
  return (
    <>
      <tr className={cn("border-b last:border-0", !g.is_active && "opacity-60")}>
        <td className="max-w-64 px-3 py-2">
          <div className="truncate font-medium" title={g.title}>{g.title || g.chat_id}</div>
          <div className="flex flex-wrap items-center gap-x-1.5 text-[11px] text-muted-foreground">
            {g.is_admin ? <span className="inline-flex items-center gap-0.5 text-success"><ShieldCheck className="size-3" />{t("botAdmin")}</span>
              : <span className="text-warning">{t("notAdmin")}</span>}
            {g.last_message_at && <span>· {fmtDate(g.last_message_at)}</span>}
            {g.is_test && <span className="rounded bg-warning/15 px-1 font-medium text-warning">{t("grpTestBadge")}</span>}
          </div>
          <select className="mt-1 h-7 rounded-md border bg-background px-1 text-[11px]" value={g.profile ?? "agents"} disabled={pending}
            aria-label={t("grpProfile")} title={t("grpProfileHint")}
            onChange={(e) => onSave({ profile: e.target.value as SupportGroup["profile"] })}>
            <option value="agents">{t("grpProfAgents")}</option>
            <option value="operators">{t("grpProfOperators")}</option>
          </select>
        </td>
        <td className="px-2 py-2 text-right tabular-nums">{g.questions_7d}</td>
        <td className="px-2 py-2">
          <select className="h-8 rounded-md border bg-background px-1.5 text-xs" value={g.mode} disabled={pending}
            aria-label={t("grpMode")} onChange={(e) => onSave({ mode: e.target.value as SupportGroup["mode"] })}>
            {(["inherit", ...MODES] as const).map((m) => <option key={m} value={m}>{t(`mode_${m}`)}</option>)}
          </select>
          {g.mode === "inherit" && <div className="mt-0.5"><ModeBadge mode={g.effective_mode} t={t} /></div>}
        </td>
        <td className="px-2 py-2 text-center">
          <Switch checked={g.in_analytics} disabled={pending} aria-label={t("grpAnalytics")}
            onCheckedChange={(v) => onSave({ in_analytics: v })} />
        </td>
        <td className="px-2 py-2 text-center">
          <Switch checked={g.creates_tasks && !g.redirect_to} disabled={pending || Boolean(g.redirect_to)} aria-label={t("grpTasks")}
            onCheckedChange={(v) => onSave({ creates_tasks: v })} />
        </td>
        <td className="px-2 py-2">
          <select className="h-8 w-full max-w-48 rounded-md border bg-background px-1.5 text-xs" value={g.redirect_to ?? ""} disabled={pending}
            aria-label={t("rdOld")} onFocus={() => setRdOpen(true)} onPointerDown={() => setRdOpen(true)}
            onChange={(e) => onSave({ redirect_to: e.target.value ? Number(e.target.value) : null })}>
            <option value="">{t("rdNone")}</option>
            {(rdOpen ? targets : targets.filter((x) => x.id === g.redirect_to)).map((x) => <option key={x.id} value={x.id}>{x.title || x.chat_id}</option>)}
          </select>
          {g.redirect_to && <div className="mt-0.5 text-[11px] text-warning">{t("rdActive", { n: g.redirect_count })}</div>}
        </td>
        <td className="px-1 py-2">
          <Button size="icon" variant="ghost" className="size-7" aria-expanded={open} aria-label={t("rdLink")} title={t("rdLink")}
            onClick={() => setOpen(!open)}><ChevronDown className={cn("size-4 transition-transform", open && "rotate-180")} /></Button>
        </td>
      </tr>
      {open && (
        <tr className="border-b bg-muted/20">
          <td colSpan={7} className="px-3 py-2">
            <RedirectRow g={g} list={list} t={t} onSave={onSave} pending={pending} />
            <div className="mt-2 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-destructive/30 p-2.5 text-xs">
              <span className="leading-snug text-muted-foreground">{t("grpLeaveHint")}</span>
              <Button size="sm" variant="destructive" disabled={pending} onClick={onLeave}>{t("grpLeave")}</Button>
            </div>
          </td>
        </tr>
      )}
    </>
  );
}

/** Guruh: eski bo'lsa — qaysi guruhga yo'naltiriladi (bot javob bermaydi, havolani yuboradi); yangi bo'lsa — havolasi. */
function RedirectRow({ g, list, t, onSave, pending }: {
  g: SupportGroup; list: SupportGroup[]; t: ST; onSave: (b: Partial<SupportGroup>) => void; pending: boolean;
}) {
  const [link, setLink] = useState(g.invite_link);
  const incoming = list.filter((x) => x.redirect_to === g.id).length;
  return (
    <div className="grid gap-2 rounded-lg bg-muted/40 p-2.5 text-xs sm:grid-cols-2">
      <label className="flex items-start gap-2 sm:col-span-2">
        <Switch checked={g.is_test} disabled={pending} aria-label={t("grpTest")} onCheckedChange={(v) => onSave({ is_test: v })} />
        <span className="grid gap-0.5">
          <span className="font-medium">{t("grpTest")}</span>
          <span className="leading-snug text-muted-foreground">{t("grpTestHint")}</span>
        </span>
      </label>
      <label className="grid gap-1">
        <span className="text-muted-foreground">{t("rdOld")}</span>
        <select className="h-8 rounded-md border bg-background px-2 text-xs" value={g.redirect_to ?? ""} disabled={pending}
          onChange={(e) => onSave({ redirect_to: e.target.value ? Number(e.target.value) : null })}>
          <option value="">{t("rdNone")}</option>
          {list.filter((x) => x.id !== g.id && !x.redirect_to).map((x) => <option key={x.id} value={x.id}>{x.title || x.chat_id}</option>)}
        </select>
        {g.redirect_to && <span className="text-warning">{t("rdActive", { n: g.redirect_count })}</span>}
        {g.redirect_to && !g.sees_all && <span className="leading-snug text-destructive">{t("rdBlind")}</span>}
      </label>
      <label className="grid gap-1">
        <span className="text-muted-foreground">
          {g.redirect_to ? t("rdLinkOld") : t("rdLink")}{incoming > 0 && <> · {t("rdIncoming", { n: incoming })}</>}
        </span>
        <Input value={link} onChange={(e) => setLink(e.target.value)} className="h-8 text-xs"
          placeholder={(g.redirect_to ? list.find((x) => x.id === g.redirect_to)?.link : g.link) || "https://t.me/+..."}
          onBlur={() => link !== g.invite_link && onSave({ invite_link: link })} />
        {!g.invite_link && g.link && <span className="truncate text-muted-foreground">{t("rdAuto")}: {g.link}</span>}
        {incoming > 0 && !g.link && !g.invite_link && <span className="text-warning">{t("rdNoLink")}</span>}
      </label>
    </div>
  );
}

/* ---------------------------------------------------------------- sozlamalar (javob berish, rasmlar, umumiy) */
type Form = Omit<SupportSettings, "ocr_available" | "ocr_languages" | "ai_ready" | "ai_quota_left" | "has_api_hash">;
type Part = "answering" | "images" | "general" | "ai" | "owners" | "hours";

function SettingsForm({ t, part }: { t: ST; part: Part }) {
  const q = useQuery({ queryKey: ["support", "settings"], queryFn: supportApi.settings });
  if (!q.data) return <Skeleton className="h-64" />;
  // har refetch'da qayta yaratilmaydi (avval key={dataUpdatedAt} edi: saqlash -> refetch -> qayta yaratish -> fokusdagi
  // maydon blur -> yana saqlash — /support/settings/ ga to'xtovsiz so'rovlar). Mahalliy holat — tahrir manbai.
  return <SettingsFields key={part} s={q.data} t={t} part={part} />;
}

function SettingsFields({ s, t, part }: { s: SupportSettings; t: ST; part: Part }) {
  const [f, setF] = useState<Form>({ ...s });
  const [hash, setHash] = useState("");
  // kalitlar bosilishi bilan saqlanadi; raqam va matn maydonlari — «Saqlash» tugmasi bilan
  const toggle = useSupportMutation((body: Partial<Form>) => supportApi.saveSettings(body), t("saved"));
  const save = useSupportMutation(() => {
    const body: Record<string, unknown> = { ...f };
    delete body.api_hash;
    if (hash) body.api_hash = hash;
    return supportApi.saveSettings(body);
  }, t("saved"));
  const num = (k: keyof Form) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: Number(e.target.value) || 0 });
  // maydondan chiqilganda — faqat qiymat serverdagidan farq qilsa saqlanadi (bir martalik so'rov)
  const blurSave = (k: keyof Form) => () => {
    if (f[k] !== s[k as keyof SupportSettings] && !toggle.isPending) toggle.mutate({ [k]: f[k] } as Partial<Form>);
  };
  const sw = (k: keyof Form, label: string, hint?: React.ReactNode) => (
    <SettingRow label={label} hint={hint}>
      <Switch checked={Boolean(f[k])} disabled={toggle.isPending}
        onCheckedChange={(v) => { setF({ ...f, [k]: v }); toggle.mutate({ [k]: v } as Partial<Form>); }} />
    </SettingRow>
  );
  const field = (label: string, hint: string | undefined, input: React.ReactNode) => (
    <SettingRow label={label} hint={hint}><div className="w-36 sm:w-44">{input}</div></SettingRow>
  );
  // qo'lda saqlanadigan maydonlar (raqam/matn) — bitta yopishqoq panel: faqat o'zgarish bo'lsa ko'rinadi
  const dirty = (Object.keys(f) as (keyof Form)[]).filter((k) => k !== "api_hash"
    && JSON.stringify(f[k] ?? null) !== JSON.stringify(s[k as keyof SupportSettings] ?? null)).length + (hash ? 1 : 0);
  const saveBar = dirty > 0 && !toggle.isPending ? (
    <div className="sticky bottom-3 z-20 flex flex-wrap items-center gap-2 rounded-xl border border-warning/40 bg-card/95 px-3 py-2 shadow-lg backdrop-blur">
      <span className="flex-1 text-sm">{t("unsavedN", { n: dirty })}</span>
      <Button size="sm" variant="ghost" onClick={() => { setF({ ...s }); setHash(""); }}>{t("cancel")}</Button>
      <Button size="sm" disabled={save.isPending} onClick={() => save.mutate(undefined, { onSuccess: () => setHash("") })}>
        <Save className="size-4" />{t("save")}
      </Button>
    </div>
  ) : null;

  if (part === "hours") {
    const days = new Set(String(f.work_days ?? "").split(",").filter(Boolean).map(Number));
    const toggleDay = (d: number) => {
      const next = new Set(days);
      if (next.has(d)) next.delete(d); else next.add(d);
      setF({ ...f, work_days: [...next].sort().join(",") });
    };
    return (
      <div className="grid gap-3">
        <Section title={t("workTitle")} hint={t("workHint")} open>
          <div className="flex flex-wrap items-end gap-3">
            <label className="grid gap-1 text-xs">{t("workFrom")}
              <Input type="number" min={0} max={23} value={f.work_from} onChange={num("work_from")} className="h-9 w-24" /></label>
            <label className="grid gap-1 text-xs">{t("workTo")}
              <Input type="number" min={1} max={24} value={f.work_to} onChange={num("work_to")} className="h-9 w-24" /></label>
            <div className="grid gap-1 text-xs">{t("workDays")}
              <div className="flex gap-1">
                {[0, 1, 2, 3, 4, 5, 6].map((d) => (
                  <button key={d} type="button" onClick={() => toggleDay(d)} aria-pressed={days.has(d)}
                    className={`h-9 w-10 rounded-md border text-xs ${days.has(d) ? "border-primary bg-primary text-primary-foreground" : "bg-background text-muted-foreground"}`}>
                    {t(`wd${d}` as SKey)}
                  </button>
                ))}
              </div>
            </div>
          </div>
        </Section>
        {saveBar}
      </div>
    );
  }
  if (part === "owners") {
    return (
      <div className="grid gap-3">
        <Section title={t("t_owners")} hint={t("t_ownersHint")} open>
          <CategoryOwners t={t} value={f.category_owners} backups={f.category_backups}
            onSave={(v) => { setF({ ...f, category_owners: v }); toggle.mutate({ category_owners: v }); }}
            onSaveBackup={(v) => { setF({ ...f, category_backups: v }); toggle.mutate({ category_backups: v }); }} />
        </Section>
        <Section title={t("t_opOwners")} hint={t("t_opOwnersHint")}>
          <CategoryOwners t={t} value={f.operator_owners} backups={f.operator_backups}
            onSave={(v) => { setF({ ...f, operator_owners: v }); toggle.mutate({ operator_owners: v }); }}
            onSaveBackup={(v) => { setF({ ...f, operator_backups: v }); toggle.mutate({ operator_backups: v }); }} />
        </Section>
      </div>
    );
  }
  if (part === "answering") {
    return (
      <div className="grid gap-3">
        <Section title={t("polTitle")} hint={t("polHint")} open>
          <div className="grid gap-2">
            <Segmented value={f.answer_policy ?? "all"} className="w-full sm:w-auto"
              onChange={(v) => { setF({ ...f, answer_policy: v }); toggle.mutate({ answer_policy: v }); }}
              options={(["standard", "kb", "all"] as const).map((v) => ({ value: v, label: t(`pol_${v}` as SKey) }))} />
            <p className="rounded-lg bg-muted/50 p-2.5 text-xs leading-relaxed">{t(`pol_${f.answer_policy ?? "all"}_h` as SKey)}</p>
          </div>
        </Section>
        <Section title={t("grpReply")} hint={t("behaviorHint")}>
          {sw("mention_asker", t("t_mentionAsker"), t("t_mentionAskerHint"))}
          {sw("mention_supervisor", t("t_mentionSv"), t("t_mentionSvHint"))}
          {sw("mention_responsible", t("t_mention"))}
          {sw("escalation_ack", t("t_escalation"))}
          {sw("feedback_buttons", t("t_feedback"))}
          {sw("thanks_reaction", t("t_thanks"), t("t_thanksHint"))}
          {sw("answer_test_note", t("t_answerNote"), t("t_answerNoteHint"))}
          {sw("review_button", t("t_reviewBtn"), t("t_reviewBtnHint"))}
          {field(t("t_keepDays"), t("t_keepDaysHint"),
            <Input type="number" min={0} max={3650} value={f.answer_keep_days} onChange={num("answer_keep_days")}
              onBlur={blurSave("answer_keep_days")} />)}
          {sw("ask_first_prompt", t("t_askFirst"))}
          {field(t("t_askTimeout"), t("t_askTimeoutHint"),
            <Input type="number" min={1} max={240} value={f.ask_timeout} onChange={num("ask_timeout")}
              onBlur={blurSave("ask_timeout")} />)}
          {field(t("t_massWindow"), t("t_massWindowHint"),
            <Input type="number" min={5} max={1440} value={f.mass_window} onChange={num("mass_window")}
              onBlur={blurSave("mass_window")} />)}
          {field(t("t_massCount"), t("t_massCountHint"),
            <Input type="number" min={0} max={50} value={f.mass_count} onChange={num("mass_count")}
              onBlur={blurSave("mass_count")} />)}
          {field(t("t_massAnswer"), t("t_massAnswerHint"),
            <Input type="number" min={0} max={168} value={f.mass_answer_hours} onChange={num("mass_answer_hours")}
              onBlur={blurSave("mass_answer_hours")} />)}
          {sw("promo_add_short", t("t_promoShort"), t("t_promoShortHint"))}
          {sw("card_next_step", t("t_cardNext"), t("t_cardNextHint"))}
          {sw("contact_lookup", t("t_contacts"), t("t_contactsHint"))}
          {field(t("t_collapse"), t("t_collapseHint"),
            <Input type="number" min={0} max={1440} value={f.collapse_after} onChange={num("collapse_after")}
              onBlur={blurSave("collapse_after")} />)}
          {field(t("t_threadWindow"), t("t_threadWindowHint"),
            <Input type="number" min={0} max={240} value={f.thread_window} onChange={num("thread_window")}
              onBlur={blurSave("thread_window")} />)}
        </Section>
        <Section title={t("t_confirm")} hint={t("t_confirmHint")}>
          {sw("confirm_resolution", t("t_confirm"), t("t_confirmHint"))}
          {f.confirm_resolution && field(t("t_confirmAfter"), undefined,
            <Input type="number" min={0} value={f.confirm_after} onChange={num("confirm_after")}
              onBlur={blurSave("confirm_after")} />)}
          {sw("react_accept", t("t_react"), t("t_reactHint"))}
          {f.confirm_resolution && field(t("t_askStaff"), t("t_askStaffHint"),
            <Input type="number" min={0} max={1440} value={f.ask_staff_after} onChange={num("ask_staff_after")}
              onBlur={blurSave("ask_staff_after")} />)}
          {f.confirm_resolution && field(t("t_reask"), t("t_reaskHint"),
            <Input type="number" min={0} max={2880} value={f.reask_after} onChange={num("reask_after")}
              onBlur={blurSave("reask_after")} />)}
          {f.confirm_resolution && field(t("t_remindMax"), t("t_remindMaxHint"),
            <Input type="number" min={1} max={10} value={f.remind_max} onChange={num("remind_max")}
              onBlur={blurSave("remind_max")} />)}
        </Section>
        <Section title={t("grpLearn")} hint={t("grpLearnHint")}>
          {sw("self_learning", t("t_selfLearn"), t("t_selfLearnHint"))}
          {sw("answer_variety", t("t_variety"), t("t_varietyHint"))}
          {sw("progress_messages", t("t_progress"), t("t_progressHint"))}
          <SettingRow label={t("t_autoLevel")} hint={t("t_autoLevelHint")}>
            <Segmented size="sm" value={f.auto_approve_level}
              onChange={(v) => { setF({ ...f, auto_approve_level: v }); toggle.mutate({ auto_approve_level: v }); }}
              options={(["off", "lead", "l2", "all"] as const).map((v) => ({ value: v, label: t(`lvl_${v}` as SKey) }))} />
          </SettingRow>
          {sw("learn_from_staff", t("learn"), t("learnHint"))}
          {sw("learn_clarifications", t("t_clarify"), t("t_clarifyHint"))}
          {sw("notify_candidates", t("t_candidates"))}
          {sw("drafts_to_admin", t("t_drafts"))}
        </Section>
        <Section title={t("grpPrecision")}>
          {sw("semantic_enabled", t("t_semantic"), t("t_semanticHint"))}
          {f.semantic_enabled && field(t("t_semanticTh"), t("t_semanticThHint"),
            <Input type="number" min={50} max={99} value={f.semantic_threshold} onChange={num("semantic_threshold")}
              onBlur={blurSave("semantic_threshold")} />)}
          {sw("ai_primary", t("t_aiPrimary"), t("t_aiPrimaryHint"))}
          {field(t("aiPrimaryBelow"), t("aiPrimaryBelowHint"), <Input type="number" value={f.ai_primary_below} onChange={num("ai_primary_below")} />)}
          {field(t("faqTh"), t("faqThHint"), <Input type="number" value={f.faq_threshold} onChange={num("faq_threshold")} />)}
          {field(t("albumWindow"), t("albumWindowHint"), <Input type="number" value={f.album_window} onChange={num("album_window")} />)}
          {field(t("mergeWindow"), t("mergeWindowHint"), <Input type="number" min={0} max={60} value={f.merge_window} onChange={num("merge_window")} />)}
          {field(t("ruleTh"), undefined, <Input type="number" value={f.route_threshold} onChange={num("route_threshold")} />)}
          {field(t("workers"), t("workersHint"), <Input type="number" min={1} max={24} value={f.workers} onChange={num("workers")} />)}
          {field(t("signature"), undefined, <Input value={f.signature} onChange={(e) => setF({ ...f, signature: e.target.value })} />)}
        </Section>
        {saveBar}
      </div>
    );
  }
  if (part === "images") {
    return (
      <div className="grid gap-3">
      <Card className="gap-0 p-4">
        <div className="mb-1 text-sm font-semibold">{t("amTitle")}</div>
        <p className="mb-2 text-xs text-muted-foreground">{t("amHint")}</p>
        <SettingRow label={t("amMode")} hint={t("amModeHint")}>
          <Segmented size="sm" value={f.media_mode}
            onChange={(v) => { setF({ ...f, media_mode: v }); toggle.mutate({ media_mode: v }); }}
            options={(["file", "photo", "off"] as const).map((v) => ({ value: v, label: t(`am_${v}` as SKey) }))} />
        </SettingRow>
        {f.media_mode !== "off" && field(t("amMax"), t("amMaxHint"),
          <Input type="number" min={1} max={10} value={f.media_max} onChange={num("media_max")} onBlur={blurSave("media_max")} />)}
        {f.media_mode !== "off" && field(t("amRepeat"), t("amRepeatHint"),
          <Input type="number" min={0} max={720} value={f.media_repeat_hours} onChange={num("media_repeat_hours")} onBlur={blurSave("media_repeat_hours")} />)}
      </Card>
      <Card className="gap-0 p-4">
        {sw("image_match", t("imgMatch"), t("imgMatchHint"))}
        {sw("image_autolabel", t("imgAuto"), t("imgAutoHint"))}
        {sw("ocr_enabled", t("ocrOn"), s.ocr_available ? t("ocrLangs", { l: s.ocr_languages }) : <span className="text-warning">{t("ocrMissing")}</span>)}
        {field(t("imgThreshold"), t("imgThresholdHint"), <Input type="number" min={2} max={20} value={f.image_threshold} onChange={num("image_threshold")} />)}
        {field(t("mediaDays"), t("mediaDaysHint"), <Input type="number" value={f.media_days} onChange={num("media_days")} />)}
        {field(t("mediaFullDays"), t("mediaFullDaysHint"), <Input type="number" min={1} max={60} value={f.media_full_days} onChange={num("media_full_days")} />)}
      </Card>
      {saveBar}
      </div>
    );
  }
  if (part === "ai") {
    return (
      <div className="grid gap-3">
        <Card className="gap-0 p-4">
          <div className="mb-1 text-sm font-semibold">{t("ai")}</div>
          <p className="mb-2 text-xs text-muted-foreground">{t("aiHint")}</p>
          {sw("ai_enabled", t("ai"), !s.ai_ready ? <span className="text-warning">{t("aiNotReady")}</span> : undefined)}
          {field(t("aiLimit"), t("aiLeft", { n: s.ai_quota_left }), <Input type="number" value={f.ai_daily_limit} onChange={num("ai_daily_limit")} />)}
          {field(t("aiMin"), undefined, <Input type="number" value={f.ai_min_confidence} onChange={num("ai_min_confidence")} />)}
        </Card>
        {saveBar}
      </div>
    );
  }
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card className="gap-0 p-4">
        <div className="mb-1 text-sm font-semibold">{t("hourCost")}</div>
        <p className="mb-2 text-xs text-muted-foreground">{t("hourCostHint")}</p>
        {field(t("hourCost"), undefined, <Input type="number" min={0} step={1000} value={f.hour_cost ?? 0} onChange={num("hour_cost")} />)}
      </Card>
      <Card className="gap-0 p-4">
        <div className="mb-1 text-sm font-semibold">Telegram API</div>
        <p className="mb-2 text-xs text-muted-foreground">{t("apiHint")}</p>
        <FormRow label={t("apiId")}><Input value={f.api_id} onChange={(e) => setF({ ...f, api_id: e.target.value })} /></FormRow>
        <FormRow label={t("apiHash")} hint={s.has_api_hash ? s.api_hash : undefined} className="mt-3">
          <Input value={hash} onChange={(e) => setHash(e.target.value)} type="password" autoComplete="off" placeholder={s.api_hash || ""} />
        </FormRow>
      </Card>
      <div className="lg:col-span-2">{saveBar}</div>
    </div>
  );
}

/** Yig'iladigan sozlamalar bo'limi (akkordeon): sarlavha, qisqa izoh. */
function Section({ title, hint, open, children }: { title: string; hint?: string; open?: boolean; children: React.ReactNode }) {
  return (
    <details open={open} className="group rounded-xl border bg-card shadow-xs">
      <summary className="flex cursor-pointer list-none items-center gap-3 px-4 py-3 [&::-webkit-details-marker]:hidden">
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-semibold">{title}</span>
          {hint && <span className="mt-0.5 block text-xs text-muted-foreground">{hint}</span>}
        </span>
        <ChevronDown className="size-4 shrink-0 text-muted-foreground transition-transform group-open:rotate-180" />
      </summary>
      <div className="border-t px-4 pb-3 pt-1">{children}</div>
    </details>
  );
}

/* ---------------------------------------------------------------- Telegram foydalanuvchilar <-> kontaktlar */
function TgUsersSection({ t }: { t: ST }) {
  const users = useQuery({ queryKey: ["support", "tg-users"], queryFn: () => supportApi.tgUsers() });
  const hr = useHrLabels();
  const columns: Column<TgUserInfo>[] = [
    {
      key: "name", header: "Telegram", sort: (u) => (u.name || u.username || "").toLowerCase(),
      cell: (u) => (
        <div className="min-w-44">
          <div className="font-medium">{u.name || "—"}</div>
          <div className="flex flex-wrap items-center gap-1 text-xs text-muted-foreground">
            {u.username && <span>@{u.username}</span>}
            {u.is_staff && <Badge variant="outline" className="font-normal">{t("staffBadge")}: {u.staff_name}</Badge>}
          </div>
        </div>
      ),
    },
    { key: "person", header: t("tgStaff"), sort: (u) => u.staff_person_name || null, className: "min-w-64", cell: (u) => <TgLinkCell u={u} t={t} /> },
    { key: "hr", header: hr.title, sort: (u) => u.person_card?.full_name || null, className: "min-w-56", cell: (u) => <TgHrCell u={u} labels={hr} /> },
    { key: "sv", header: t("tgSupervisor"), sort: (u) => u.supervisor || null, cell: (u) => <span className="text-sm">{u.supervisor || "—"}</span> },
    { key: "msgs", header: t("anMessages"), align: "right", sort: (u) => u.msg_count ?? 0, cell: (u) => <span className="font-mono text-xs">{u.msg_count ?? 0}</span> },
    { key: "q", header: t("anQuestions"), align: "right", sort: (u) => u.questions, cell: (u) => <span className="font-mono text-xs">{u.questions}</span> },
    { key: "seen", header: t("lastSeen"), align: "right", sort: (u) => u.last_seen, cell: (u) => <span className="whitespace-nowrap text-xs text-muted-foreground">{fmtDate(u.last_seen)}</span> },
  ];
  return (
    <section>
      <h3 className="mb-1 inline-flex items-center gap-1.5 text-sm font-semibold"><Link2 className="size-4" />{t("tgUsers")}</h3>
      <p className="mb-3 text-xs text-muted-foreground">{t("tgUsersHint")}</p>
      <DataTable rows={users.data} loading={users.isLoading} columns={columns} rowKey={(u) => u.id} t={t}
        initialSort={{ key: "seen", dir: "desc" }}
        search={(u) => [u.name, u.username, u.staff_name, u.staff_person_name, u.project, u.supervisor, u.person_card?.full_name ?? ""].join(" ")}
        filters={[
          { value: "all", label: t("dtAll"), test: () => true },
          { value: "staff", label: t("dtStaff"), test: (u) => u.is_staff },
          { value: "linked", label: t("dtAgents"), test: (u) => !!u.staff_person },
          { value: "none", label: t("dtUnlinked"), test: (u) => !u.is_staff && !u.staff_person },
        ]} />
    </section>
  );
}

/** HR2: support kontaktining PRBC kadri — ro'yxatdagi karta; «tanlash» — qidiruv (bog'langanda F.I.Sh., lavozim, bo'lim, telefon kadrdan). */
function TgHrCell({ u, labels }: { u: TgUserInfo; labels: HrLabels }) {
  const qc = useQueryClient();
  const [editing, setEditing] = useState(false);
  const p = u.person_card;
  if (editing) {
    return <HrLink target="tg_user" id={u.id} labels={labels} compact autoEdit
      onClose={() => { setEditing(false); qc.invalidateQueries({ queryKey: ["support", "tg-users"] }); }} />;
  }
  return (
    <div className="flex items-start justify-between gap-2">
      {p ? (
        <span className="min-w-0 text-sm">{p.full_name}
          {p.status === "left" && <Badge variant="destructive" className="ml-1">{labels.left}</Badge>}
          <span className="block truncate text-xs text-muted-foreground">{[p.position, p.department].filter(Boolean).join(" · ")}</span>
        </span>
      ) : <span className="text-xs text-muted-foreground">{labels.none}</span>}
      <Button size="sm" variant="ghost" className="shrink-0" onClick={() => setEditing(true)}>{labels.change}</Button>
    </div>
  );
}

function TgLinkCell({ u, t }: { u: TgUserInfo; t: ST }) {
  const [editing, setEditing] = useState(false);
  const [q, setQ] = useState("");
  const found = useQuery({ queryKey: ["support", "staff-people", q], queryFn: () => supportApi.staffPeople(q), enabled: editing && q.length >= 2 });
  const link = useSupportMutation((id: number | null) => supportApi.linkTgUser(u.id, id), t("saved"));
  if (!editing) {
    return (
      <div className="flex items-center justify-between gap-2">
        {u.staff_person ? (
          <span className="min-w-0 text-sm">{u.staff_person_name}
            <span className="block truncate text-xs text-muted-foreground">{u.staff_person_role} · {u.project}{u.link === "auto" ? ` · ${t("tgAuto")}` : ""}</span>
          </span>
        ) : <span className="text-xs text-muted-foreground">{u.link === "none" ? t("tgNone") : "—"}</span>}
        <Button size="sm" variant="ghost" className="shrink-0" onClick={() => setEditing(true)}>{t("edit")}</Button>
      </div>
    );
  }
  return (
    <div className="grid gap-1.5">
      <div className="relative"><Search className="absolute left-2 top-2 size-4 text-muted-foreground" />
        <Input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("tgSearch")} className="h-8 pl-7" /></div>
      <div className="grid max-h-56 gap-0.5 overflow-auto">
        {(found.data ?? []).map((p) => (
          <button key={p.id} type="button" className="rounded-md px-2 py-1 text-left text-xs hover:bg-muted"
            onClick={() => link.mutate(p.id, { onSuccess: () => setEditing(false) })}>
            <span className="font-medium">{p.name}</span> · {p.role} · {p.project}{p.manager ? ` · ${t("tgSupervisor")}: ${p.manager}` : ""}
          </button>
        ))}
      </div>
      <div className="flex gap-1">
        <Button size="sm" variant="ghost" onClick={() => link.mutate(null, { onSuccess: () => setEditing(false) })}>{t("tgUnlink")}</Button>
        <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>{t("cancel")}</Button>
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------- xodimlar */
function StaffSection({ t }: { t: ST }) {
  const q = useQuery({ queryKey: ["support", "staff"], queryFn: supportApi.staff });
  const hr = useHrLabels();
  const hrCards = useHrCards("member").data;
  const teams = Array.from(new Set((q.data ?? []).map((s) => s.team).filter(Boolean)));
  const columns: Column<StaffRow>[] = [
    { key: "name", header: t("staff"), sort: (s) => s.name.toLowerCase(),
      cell: (s) => {
        const c = s.type === "member" ? hrCards?.[String(s.id)] : undefined;  // HR3: PRBC kadri — lavozim / holat bir manbadan
        return (
          <div className="min-w-40 font-medium">{s.name}<HrLeftBadge card={c} label={hr.left} />
            <div className="text-xs font-normal text-muted-foreground">{s.role}</div>
            {c && c.position && c.position !== s.role && <div className="text-[11px] font-normal text-muted-foreground">PRBC: {[c.position, c.department].filter(Boolean).join(" · ")}</div>}
          </div>
        );
      } },
    { key: "team", header: t("team"), sort: (s) => s.team || null,
      cell: (s) => (s.team ? <Badge variant="outline" className="font-normal">{s.team}</Badge> : <span className="text-xs text-muted-foreground">—</span>) },
    { key: "level", header: "L", sort: (s) => s.level || null, cell: (s) => <span className="text-xs">{s.level}</span> },
    { key: "tg", header: "Telegram", sort: (s) => s.telegram || null,
      cell: (s) => (
        <span className="whitespace-nowrap text-xs">{s.telegram ? `@${s.telegram.replace(/^@/, "")}` : "ID"}
          {s.linked && <span className="ml-1 text-success">· {t("linked")}</span>}</span>
      ) },
    { key: "phone", header: "☎", cell: (s) => <span className="whitespace-nowrap text-xs text-muted-foreground">{s.phone}</span> },
  ];
  return (
    <section>
      <h3 className="mb-1 text-sm font-semibold">{t("staff")}</h3>
      <p className="mb-3 text-xs text-muted-foreground">{t("staffHint")}</p>
      <DataTable rows={q.data} loading={q.isLoading} columns={columns} rowKey={(s) => `${s.type}-${s.id}`} t={t}
        initialSort={{ key: "name", dir: "asc" }} maxHeight="60vh"
        search={(s) => [s.name, s.role, s.team, s.telegram, s.phone].join(" ")}
        filters={[{ value: "all", label: t("dtAll"), test: () => true },
          ...teams.map((tm) => ({ value: `team:${tm}`, label: tm, test: (s: StaffRow) => s.team === tm }))]} />
    </section>
  );
}

/* ---------------------------------------------------------------- guruh tarixi (MTProto, faqat o'qish) */
/** Toifa bo'yicha mas'ul — butun tizimda ustun (masalan, barcha aksiya savollari — operatorga). Bo'sh — odatdagi mas'ul. */
/** Toifa mas'uli: xodimlar va jamoa a'zolari (Pro-target, supervayzerlar...) — jamoa bo'yicha guruhlangan ro'yxat.
 *  Qiymat: xodim — id, jamoa a'zosi — "c:<id>". */
function CategoryOwners({ t, value, backups, onSave, onSaveBackup }: {
  t: ST; value: Record<string, number | string> | null; backups: Record<string, number | string> | null;
  onSave: (v: Record<string, number | string>) => void; onSaveBackup: (v: Record<string, number | string>) => void;
}) {
  const staff = useQuery({ queryKey: ["support", "staff"], queryFn: supportApi.staff, staleTime: 60_000 });
  const cstats = useQuery({ queryKey: ["support", "category-stats"], queryFn: () => supportApi.categoryStats(30), staleTime: 5 * 60_000 });
  const members = (staff.data ?? []).filter((r) => r.type === "member");
  // tanlangan mas'ul nomi (xodim, jamoa a'zosi yoki butun jamoa) — haqiqatda javob berganlar bilan solishtirish uchun
  const ownerName = (v: number | string | undefined) => {
    if (v == null) return "";
    const rows = staff.data ?? [];
    if (typeof v === "string") return rows.find((r) => r.type === "contact" && `c:${r.id}` === v)?.name ?? "";
    return rows.find((r) => r.type === "member" && r.id === v)?.name ?? rows.find((r) => r.team_id === v)?.team ?? "";
  };
  // jamoa: kontaktlari (Ulug'bek...) va jamoaga qo'shilgan yakka xodimlar (Kamoliddin, Timur)
  const teams = new Map<string, StaffRow[]>();
  for (const r of staff.data ?? []) {
    if (r.type === "contact" || r.team_id != null) teams.set(r.team || "—", [...(teams.get(r.team || "—") ?? []), r]);
  }
  const cur = value ?? {};
  const bak = backups ?? {};
  const put = (src: Record<string, number | string>, cat: string, v: string, save: (x: Record<string, number | string>) => void) => {
    const next = { ...src };
    if (v) next[cat] = v.startsWith("c:") ? v : Number(v); else delete next[cat];
    save(next);
  };
  const options = (
    <>
      <optgroup label={t("ownerStaff")}>
        {members.map((m) => <option key={`m${m.id}`} value={m.id}>{m.name}{m.role ? ` — ${m.role}` : ""}</option>)}
      </optgroup>
      {[...teams.entries()].map(([team, list]) => {
        const tid = list.find((m) => m.team_id != null)?.team_id;
        return (
          <optgroup key={team} label={team}>
            {tid != null && (
              /* butun jamoa — barcha a'zolari belgilanadi (masalan Pro-target: Guzel va Eldar) */
              <option key={`t${tid}`} value={tid}>
                {t("ownerTeam")}: {team} ({list.map((m) => m.name.split(" ")[0]).join(", ")})
              </option>
            )}
            {list.filter((m) => m.type === "contact").map((m) => (
              <option key={`c${m.id}`} value={`c:${m.id}`}>{m.name}{m.role ? ` — ${m.role}` : ""}</option>
            ))}
          </optgroup>
        );
      })}
    </>
  );
  const sel = "h-8 w-full min-w-0 truncate rounded-md border bg-background px-2 text-sm";
  return (
    <div className="grid gap-2">
      <div className="hidden grid-cols-[minmax(96px,140px)_minmax(0,1fr)_minmax(0,1fr)] gap-2 text-xs text-muted-foreground sm:grid">
        <span />
        <span>{t("ownerMain")}</span>
        <span>{t("ownerBackup")}</span>
      </div>
      {SYS_CATEGORIES.map((c) => (
        <div key={c} className="grid grid-cols-[minmax(96px,140px)_minmax(0,1fr)] items-center gap-2 text-sm sm:grid-cols-[minmax(96px,140px)_minmax(0,1fr)_minmax(0,1fr)]">
          <CatLabel t={t} label={t(`cat_${c}` as SKey)} set={cur[c] != null} owner={ownerName(cur[c])} stat={cstats.data?.[c]} />
          <select aria-label={`${t(`cat_${c}` as SKey)} — ${t("ownerMain")}`} className={sel}
            value={cur[c] != null ? String(cur[c]) : ""} onChange={(e) => put(cur, c, e.target.value, onSave)}>
            <option value="">{t("ownerDefault")}</option>
            {options}
          </select>
          <select aria-label={`${t(`cat_${c}` as SKey)} — ${t("ownerBackup")}`} disabled={cur[c] == null}
            className={cn(sel, "col-start-2 sm:col-start-auto")}
            value={bak[c] != null ? String(bak[c]) : ""} onChange={(e) => put(bak, c, e.target.value, onSaveBackup)}>
            <option value="">{t("ownerNoBackup")}</option>
            {options}
          </select>
        </div>
      ))}
      <p className="text-xs text-muted-foreground">{t("ownerBackupHint")}</p>
    </div>
  );
}

/** Toifa nomi + oxirgi 30 kunda savollar soni va kim haqiqatda javob bergan; mas'ul mos kelmasa — sariq belgi. */
function CatLabel({ t, label, set, owner, stat }: {
  t: ST; label: string; set: boolean; owner: string;
  stat?: { questions: number; answered_by: { name: string; count: number }[]; teams: string[] };
}) {
  const top = stat?.answered_by ?? [];
  const names = [...top.map((x) => x.name), ...(stat?.teams ?? [])].map((x) => x.toLowerCase());
  const mismatch = set && !!owner && top.length > 0 && !names.includes(owner.toLowerCase());
  return (
    <span className="grid leading-tight">
      <span className={cn(set ? "font-medium" : "text-muted-foreground", mismatch && "text-warning")}>
        {mismatch && <span aria-hidden>⚠ </span>}{label}
      </span>
      {stat && (
        <span className="truncate text-[11px] text-muted-foreground" title={mismatch ? t("ownMismatch", { who: top.map((x) => x.name).join(", ") }) : undefined}>
          {t("ownStat", { n: stat.questions })}{top.length > 0 && ` · ${top.slice(0, 2).map((x) => `${x.name.split(" ")[0]} ${x.count}`).join(", ")}`}
        </span>
      )}
    </span>
  );
}

function HistorySection({ t }: { t: ST }) {
  const st = useQuery({ queryKey: ["support", "settings"], queryFn: supportApi.settings });
  const groups = useSupportGroups();
  const jobs = useQuery({
    queryKey: ["support", "history"], queryFn: supportApi.historyJobs,
    refetchInterval: (q) => ((q.state.data ?? []).some((j: HistoryJob) => j.status === "queued" || j.status === "running") ? 4000 : 30_000),
  });
  const s = st.data;
  const [phone, setPhone] = useState("+998");
  const [agree, setAgree] = useState(false);
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [group, setGroup] = useState("");
  const [all, setAll] = useState(false);
  const [days, setDays] = useState<number | null>(null);
  const [photos, setPhotos] = useState<boolean | null>(null);
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [when, setWhen] = useState<"now" | "night" | "at">("night");
  const [at, setAt] = useState("");
  const [night, setNight] = useState<{ a: number; b: number } | null>(null);
  const saveNight = useSupportMutation((b: { history_night_from: number; history_night_to: number }) => supportApi.saveSettings(b), t("saved"));
  const send = useSupportMutation(() => supportApi.mtSendCode(phone), (r) => (r.need_password ? t("mtNeedPassword") : t("mtCodeSent", { p: r.mtproto_phone })));
  const sign = useSupportMutation(() => supportApi.mtSignIn(code, password),
    (r) => (r.need_password ? t("mtNeedPassword") : t("mtConnected", { u: r.mtproto_user })));
  const out = useSupportMutation(() => supportApi.mtLogout(), t("saved"));
  const start = useSupportMutation(() => supportApi.startHistory({
    groups: all ? "all" : [Number(group)], days: days ?? s?.history_days ?? 30, photos: photos ?? s?.history_photos ?? true,
    date_from: from || undefined, date_to: to || undefined, schedule: when === "at" ? at : when,
  }), t("saved"));
  if (!s) return <Skeleton className="h-40" />;
  const ready = !!s.api_id && s.has_api_hash;

  return (
    <section>
      <p className="mb-3 text-xs text-muted-foreground">{t("historyHint")}</p>
      <Card className="gap-4 p-4">
        {!s.mtproto_available && <p className="text-sm text-warning">{t("mtNotInstalled")}</p>}
        {!ready && <p className="text-sm text-warning">{t("mtNeedApi")}</p>}
        {s.mtproto_connected ? (
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className="size-2 rounded-full bg-success" />{t("mtConnected", { u: s.mtproto_user })}
            <Button size="sm" variant="ghost" className="text-destructive" disabled={out.isPending} onClick={() => out.mutate(undefined)}>
              <LogOut className="size-4" />{t("mtLogout")}
            </Button>
          </div>
        ) : ready && s.mtproto_available && (
          <div className="grid gap-3">
            <p className="text-sm text-muted-foreground">{t("mtNotConnected")}</p>
            <div className="rounded-lg border border-warning/50 bg-warning/5 p-3 text-xs leading-relaxed">
              <b>{t("mtSafetyTitle")}</b>
              <ul className="mt-1 list-disc pl-4">
                <li>{t("mtSafe1")}</li><li>{t("mtSafe2")}</li><li>{t("mtSafe3")}</li><li>{t("mtSafe4")}</li>
              </ul>
              <label className="mt-2 flex items-center gap-2 text-sm"><Switch checked={agree} onCheckedChange={setAgree} />{t("mtAgree")}</label>
            </div>
            <div className="grid gap-3 sm:grid-cols-[1fr_auto]">
              <FormRow label={t("mtPhone")}><Input value={phone} onChange={(e) => setPhone(e.target.value)} /></FormRow>
              <Button variant="outline" className="self-end" disabled={!agree || phone.length < 10 || send.isPending} onClick={() => send.mutate(undefined)}>
                <Send className="size-4" />{t("mtSendCode")}
              </Button>
            </div>
            {s.mtproto_pending && (
              <div className="grid gap-3 sm:grid-cols-[1fr_1fr_auto]">
                <FormRow label={t("mtCode")} hint={t("mtCodeSent", { p: s.mtproto_phone })}>
                  <Input value={code} onChange={(e) => setCode(e.target.value)} inputMode="numeric" autoComplete="one-time-code" />
                </FormRow>
                <FormRow label={t("mtPassword")} hint={s.mtproto_need_password ? t("mtNeedPassword") : undefined}>
                  <Input value={password} onChange={(e) => setPassword(e.target.value)} type="password" autoComplete="off" />
                </FormRow>
                <Button className="self-end" disabled={(!code && !password) || sign.isPending} onClick={() => sign.mutate(undefined)}>{t("mtSignIn")}</Button>
              </div>
            )}
          </div>
        )}

        {s.mtproto_connected && (
          <div className="grid gap-3">
            <div className="grid gap-3 sm:grid-cols-[2fr_auto]">
              <FormRow label={t("histGroup")}>
                {all ? <Input disabled value={t("histAll")} /> : (
                  <SearchPicker value={group} onChange={setGroup} className="w-full"
                    options={(groups.data ?? []).filter((g) => g.is_active).map((g) => ({ id: g.id, title: g.title || String(g.chat_id), sub: t("q7") + ": " + g.questions_7d }))}
                    placeholder={t("histGroup")} searchPlaceholder={t("search")} emptyText={t("pickNone")} />
                )}
              </FormRow>
              <label className="flex items-center gap-2 self-end pb-2 text-sm">
                <Switch checked={all} onCheckedChange={setAll} />{t("histAll")}
              </label>
            </div>
            <div className="grid gap-3 sm:grid-cols-3">
              <FormRow label={t("histFrom")} hint={t("histRangeHint")}>
                <Input type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
              </FormRow>
              <FormRow label={t("histTo")}>
                <Input type="date" value={to} onChange={(e) => setTo(e.target.value)} />
              </FormRow>
              <FormRow label={t("histDays")}>
                <Input type="number" min={1} max={3650} disabled={!!from} value={days ?? s.history_days}
                  onChange={(e) => setDays(Number(e.target.value) || 1)} />
              </FormRow>
            </div>
            <div className="grid gap-3 sm:grid-cols-[auto_1fr_auto]">
              <FormRow label={t("histWhen")}>
                <Segmented size="sm" value={when} onChange={setWhen} options={[
                  { value: "now", label: t("sch_now") }, { value: "night", label: t("sch_night") }, { value: "at", label: t("sch_at") }]} />
              </FormRow>
              {when === "at" ? (
                <FormRow label={t("histAt")}><Input type="datetime-local" value={at} onChange={(e) => setAt(e.target.value)} /></FormRow>
              ) : <span />}
              <label className="flex items-center gap-2 self-end pb-2 text-sm">
                <Switch checked={photos ?? s.history_photos} onCheckedChange={setPhotos} />{t("histPhotos")}
              </label>
            </div>
            <div className="grid gap-3 sm:grid-cols-[1fr_1fr_auto]">
              <FormRow label={t("histNight")} hint={t("histNightHint")}>
                <div className="flex items-center gap-2">
                  <Input type="number" min={0} max={23} value={night?.a ?? s.history_night_from}
                    onChange={(e) => setNight({ a: Number(e.target.value), b: night?.b ?? s.history_night_to })}
                    onBlur={() => night && saveNight.mutate({ history_night_from: night.a, history_night_to: night.b })} />
                  <span>—</span>
                  <Input type="number" min={0} max={23} value={night?.b ?? s.history_night_to}
                    onChange={(e) => setNight({ a: night?.a ?? s.history_night_from, b: Number(e.target.value) })}
                    onBlur={() => night && saveNight.mutate({ history_night_from: night.a, history_night_to: night.b })} />
                </div>
              </FormRow>
              <span />
              <Button className="self-end" disabled={(!all && !group) || (when === "at" && !at) || start.isPending}
                onClick={() => start.mutate(undefined)}>
                <History className="size-4" />{t("histStart")}
              </Button>
            </div>
            <div className="rounded-lg border bg-muted/30 p-3 text-xs leading-relaxed text-muted-foreground">
              <b className="text-foreground">{t("histSafetyTitle")}.</b> {t("histSafety")}
            </div>
          </div>
        )}

        <HistoryJobs jobs={jobs.data} loading={jobs.isLoading} t={t} />
      </Card>
    </section>
  );
}

const JOB_ORDER: Record<HistoryJob["status"], number> = { running: 0, queued: 1, failed: 2, canceled: 3, done: 4 };
const fmtDay = (v: string | null | undefined) => (v ? new Date(v).toLocaleDateString() : "");

/** Guruh tarixi vazifalari: filtr (holat), qidiruv, tartiblash, sahifalash, belgilab o'chirish. O'chirish faqat ro'yxatdagi
 * yozuvni olib tashlaydi — o'rganilgan savollar, javoblar va bilim bazasi saqlanadi. */
function HistoryJobs({ jobs, loading, t }: { jobs: HistoryJob[] | undefined; loading: boolean; t: ST }) {
  const [sel, setSel] = useState<Set<number>>(new Set());
  const act = useSupportMutation((v: { id: number; action: "cancel" | "now" | "continue" | "delete" }) =>
    supportApi.historyAction(v.id, v.action), t("saved"));
  const contAll = useSupportMutation(() => supportApi.historyContinue("all"), (r) => t("jContinued", { n: r.continued }));
  const del = useSupportMutation((body: { ids?: number[]; statuses?: string[] }) => supportApi.historyDelete(body),
    (r) => { setSel(new Set()); return t("jDeleted", { n: r.deleted }); });
  const rows = jobs ?? [];
  const deletable = rows.filter((j) => j.status !== "running");
  const toggle = (id: number) => setSel((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  const allOn = deletable.length > 0 && deletable.every((j) => sel.has(j.id));
  const junk = rows.filter((j) => j.status === "canceled" || j.status === "failed").length;
  const ask = (n: number) => window.confirm(t("jDeleteConfirm", { n }));
  const range = (j: HistoryJob) => (j.date_from
    ? `${fmtDay(j.date_from)} — ${j.date_to ? fmtDay(new Date(new Date(j.date_to).getTime() - 1000).toISOString()) : t("jNowTo")}`
    : t("jLastDays", { n: j.days }));
  const tone = (s: HistoryJob["status"]) => (s === "done" ? "border-success/50 text-success" : s === "failed" || s === "canceled"
    ? "border-destructive/50 text-destructive" : s === "running" ? "border-primary/50 text-primary" : "border-warning/50 text-warning");
  const n = (v: number | undefined) => (v == null ? "—" : v.toLocaleString());
  const btn = "h-6 px-2 text-xs";

  const columns: Column<HistoryJob>[] = [
    { key: "sel", header: <input type="checkbox" aria-label={t("jSelectAll")} checked={allOn}
        onChange={() => setSel(allOn ? new Set() : new Set(deletable.map((j) => j.id)))} />,
      cell: (j) => <input type="checkbox" aria-label={t("jSelect")} disabled={j.status === "running"} checked={sel.has(j.id)}
        onChange={() => toggle(j.id)} />, className: "w-8" },
    { key: "group", header: t("histGroup"), sort: (j) => j.group_title.toLowerCase(),
      cell: (j) => <span className="font-medium">{j.group_title}</span> },
    { key: "status", header: t("jColStatus"), sort: (j) => JOB_ORDER[j.status],
      cell: (j) => (
        <span className="grid gap-0.5">
          <Badge variant="outline" className={cn("w-fit", tone(j.status))}>{t(`j_${j.status}` as SKey)}</Badge>
          {j.night_only && <span className="text-[11px] text-muted-foreground">🌙 {t("jNightOnly")}</span>}
          {j.status === "queued" && j.run_after && <span className="text-[11px] text-muted-foreground">{t("jStartsAt")}: {fmtDate(j.run_after)}</span>}
          {j.progress.paused && j.status === "queued" && <span className="max-w-56 text-[11px] text-warning">{j.progress.paused}</span>}
          {j.error && <span className="max-w-56 truncate text-[11px] text-destructive" title={j.error}>{j.error}</span>}
          {!!j.progress.flood_wait && <span className="text-[11px] text-warning">{t("jWait", { n: j.progress.flood_wait })}</span>}
        </span>) },
    { key: "range", header: t("jColRange"), sort: (j) => j.date_from ?? j.created_at, cell: (j) => <span className="whitespace-nowrap text-xs">{range(j)}</span> },
    { key: "read", header: t("jColRead"), align: "right", sort: (j) => j.progress.messages ?? -1,
      cell: (j) => (
        <span className="grid text-right text-xs tabular-nums">
          <span>{n(j.progress.messages)} {t("jMsgs")}</span>
          <span className="text-muted-foreground">{n(j.progress.photos)} {t("jPhotos")}{j.progress.skipped ? ` · ${n(j.progress.skipped)} ${t("jSkipped")}` : ""}</span>
        </span>) },
    { key: "result", header: t("jColResult"), align: "right", sort: (j) => j.progress.candidates ?? j.progress.processed ?? -1,
      cell: (j) => (
        <span className="grid text-right text-xs tabular-nums">
          {j.status === "done" ? <>
            <span>{n(j.progress.questions)} {t("jQuestions")} · {n(j.progress.candidates)} {t("jCand")}</span>
            <span className="text-muted-foreground">{n(j.progress.staff_answers)} {t("jAnswers")} · {n(j.progress.clarifications)} {t("jClar")}</span>
          </> : <span>{n(j.progress.processed)} {t("jProcessed")}</span>}
        </span>) },
    { key: "reached", header: t("jReached"), sort: (j) => j.progress.reached ?? "",
      cell: (j) => <span className="whitespace-nowrap text-xs">{fmtDay(j.progress.reached) || "—"}</span> },
    { key: "created", header: t("jColCreated"), sort: (j) => j.created_at,
      cell: (j) => <span className="grid text-xs"><span className="whitespace-nowrap">{fmtDate(j.created_at)}</span>
        <span className="text-muted-foreground">{j.created_by}</span></span> },
    { key: "act", header: "", cell: (j) => (
      <span className="flex flex-wrap justify-end gap-1">
        {j.status === "queued" && (j.run_after || j.night_only) && (
          <Button size="sm" variant="ghost" className={btn} disabled={act.isPending} onClick={() => act.mutate({ id: j.id, action: "now" })}>{t("jNow")}</Button>)}
        {(j.status === "queued" || j.status === "running") && (
          <Button size="sm" variant="ghost" className={cn(btn, "text-destructive")} disabled={act.isPending}
            onClick={() => act.mutate({ id: j.id, action: "cancel" })}>{t("jCancel")}</Button>)}
        {(j.status === "failed" || j.status === "canceled" || j.status === "done") && (
          <Button size="sm" variant="ghost" className={btn} disabled={act.isPending}
            title={t(j.status === "done" ? "jContinueDoneHint" : "jContinueHint")}
            onClick={() => act.mutate({ id: j.id, action: "continue" })}>{t("jResume")}</Button>)}
        {j.status !== "running" && (
          <Button size="icon" variant="ghost" className="size-6 text-muted-foreground hover:text-destructive" aria-label={t("jDelete")}
            title={t("jDelete")} disabled={act.isPending} onClick={() => ask(1) && act.mutate({ id: j.id, action: "delete" })}>
            <Trash2 className="size-3.5" />
          </Button>)}
      </span>) },
  ];
  const st = (s: HistoryJob["status"]) => (j: HistoryJob) => j.status === s;

  return (
    <div className="grid gap-2">
      <div className="text-sm font-medium">{t("histJobs")}</div>
      <DataTable rows={rows} loading={loading} columns={columns} rowKey={(j) => j.id} t={t} pageSize={25} maxHeight="60vh"
        initialSort={{ key: "created", dir: "desc" }}
        search={(j) => `${j.group_title} ${j.created_by} ${j.error} ${j.progress.paused ?? ""}`}
        filters={[
          { value: "all", label: t("all"), test: () => true },
          { value: "running", label: t("j_running"), test: st("running") },
          { value: "queued", label: t("j_queued"), test: st("queued") },
          { value: "done", label: t("j_done"), test: st("done") },
          { value: "failed", label: t("j_failed"), test: st("failed") },
          { value: "canceled", label: t("j_canceled"), test: st("canceled") },
        ]}
        toolbar={(
          <span className="flex flex-wrap gap-1.5">
            <Button size="sm" variant="outline" className="h-8" disabled={contAll.isPending} title={t("jContinueAllHint")}
              onClick={() => contAll.mutate(undefined)}><History className="size-4" />{t("jContinueAll")}</Button>
            {sel.size > 0 && (
              <Button size="sm" variant="outline" className="h-8 text-destructive" disabled={del.isPending}
                onClick={() => ask(sel.size) && del.mutate({ ids: [...sel] })}><Trash2 className="size-4" />{t("jDeleteSel", { n: sel.size })}</Button>)}
            {junk > 0 && (
              <Button size="sm" variant="ghost" className="h-8 text-muted-foreground" disabled={del.isPending}
                onClick={() => ask(junk) && del.mutate({ statuses: ["canceled", "failed"] })}>{t("jClean", { n: junk })}</Button>)}
          </span>
        )}
        empty={<span className="text-sm text-muted-foreground">{t("jEmpty")}</span>} />
      <p className="text-[11px] text-muted-foreground">{t("jDeleteHint")}</p>
    </div>
  );
}
