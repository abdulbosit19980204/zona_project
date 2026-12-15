"use client";

import { useQuery } from "@tanstack/react-query";
import { Megaphone, Plus, Save, Trash2 } from "lucide-react";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";

import { supportApi, type MassNotice } from "./api";
import { fmtDate, Panel, useSupportGroups, useSupportMutation } from "./common";
import type { ST } from "./i18n";

/** AN76 (b): ommaviy holat e'loni — kalit so'zlar bo'yicha bot shu matnni beradi, vazifa ochilmaydi, hisoblagich yuradi.
 *  Xodimning uzun e'loni admin chatiga «Ommaviy holat qilib qo'yilsinmi?» tugmasi bilan keladi — tugma shu yerda qoralama ochadi. */
export function NoticesEditor({ t }: { t: ST }) {
  const q = useQuery({ queryKey: ["support", "notices"], queryFn: supportApi.notices });
  const [adding, setAdding] = useState(false);
  return (
    <Panel title={t("ntcTitle")} hint={t("ntcHint")} icon={Megaphone}
      actions={<Button size="sm" variant="outline" onClick={() => setAdding(true)} disabled={adding}><Plus className="size-4" />{t("ntcAdd")}</Button>}>
      <div className="grid gap-3">
        {adding && <NoticeRow t={t} onDone={() => setAdding(false)} />}
        {(q.data ?? []).map((n) => <NoticeRow key={`${n.id}-${n.updated_at}`} n={n} t={t} />)}
        {q.data && q.data.length === 0 && !adding && <p className="text-xs text-muted-foreground">{t("ntcEmpty")}</p>}
      </div>
    </Panel>
  );
}

const toLocal = (iso: string | null | undefined) => {
  const d = iso ? new Date(iso) : new Date(Date.now() + 24 * 3600 * 1000);
  const p = (x: number) => String(x).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
};

function NoticeRow({ n, t, onDone }: { n?: MassNotice; t: ST; onDone?: () => void }) {
  const groups = useSupportGroups();
  const [f, setF] = useState({
    title: n?.title ?? "", words: (n?.keywords ?? []).join(", "), text: n?.text ?? "", text_ru: n?.text_ru ?? "",
    groups: n?.groups ?? [], ends: toLocal(n?.ends_at), active: n?.active ?? false,
  });
  const body = () => ({
    title: f.title, keywords: f.words.split(",").map((w) => w.trim()).filter(Boolean), text: f.text, text_ru: f.text_ru,
    groups: f.groups, ends_at: new Date(f.ends).toISOString(), active: f.active,
  });
  const save = useSupportMutation(() => (n ? supportApi.updateNotice(n.id, body()) : supportApi.createNotice(body())), t("saved"));
  const del = useSupportMutation(() => supportApi.deleteNotice(n!.id), t("saved"));
  const set = (patch: Partial<typeof f>) => setF({ ...f, ...patch });
  const list = (groups.data ?? []).filter((g) => g.is_active && !g.is_test);
  const toggle = (id: number) => set({ groups: f.groups.includes(id) ? f.groups.filter((x) => x !== id) : [...f.groups, id] });
  return (
    <div className="grid gap-2 rounded-lg border p-3">
      <div className="flex flex-wrap items-center gap-2">
        <Input value={f.title} onChange={(e) => set({ title: e.target.value })} placeholder={t("ntcName")} className="h-8 max-w-sm" />
        {n?.live ? <Badge>{t("ntcLive")}</Badge> : <Badge variant="outline">{n ? t("ntcOff") : t("ntcDraft")}</Badge>}
        {n && <span className="text-xs tabular-nums text-muted-foreground">{t("ntcHits", { n: n.hits })}</span>}
        <span className="ml-auto flex items-center gap-2 text-xs">
          {t("ntcActive")}<Switch checked={f.active} onCheckedChange={(v) => set({ active: v })} aria-label={t("ntcActive")} />
        </span>
      </div>
      <Input value={f.words} onChange={(e) => set({ words: e.target.value })} placeholder={t("ntcWords")} className="h-8 font-mono text-xs"
        aria-label={t("ntcWords")} />
      <div className="grid gap-2 md:grid-cols-2">
        <Textarea value={f.text} onChange={(e) => set({ text: e.target.value })} placeholder={t("ntcText")} rows={4} aria-label={t("ntcText")} />
        <Textarea value={f.text_ru} onChange={(e) => set({ text_ru: e.target.value })} placeholder={t("ntcTextRu")} rows={4} aria-label={t("ntcTextRu")} />
      </div>
      <div className="grid gap-1">
        <span className="text-xs text-muted-foreground">{f.groups.length ? t("ntcGroups") : t("ntcAllGroups")}</span>
        <div className="flex flex-wrap gap-1">
          {list.map((g) => (
            <button key={g.id} type="button" onClick={() => toggle(g.id)} aria-pressed={f.groups.includes(g.id)}
              className={`rounded-md border px-2 py-0.5 text-xs ${f.groups.includes(g.id) ? "border-primary bg-primary/10 text-primary" : "text-muted-foreground"}`}>
              {g.title || g.chat_id}
            </button>
          ))}
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <label className="flex items-center gap-2">{t("ntcEnds")}
          <Input type="datetime-local" value={f.ends} onChange={(e) => set({ ends: e.target.value })} className="h-8 w-auto" />
        </label>
        {n?.source_text && <span className="truncate text-muted-foreground" title={n.source_text}>{t("ntcSource", { who: n.created_by || "—" })}</span>}
        {n && <span className="text-muted-foreground">{fmtDate(n.created_at)}</span>}
        <span className="ml-auto flex gap-2">
          {n && (
            <Button size="sm" variant="ghost" onClick={() => window.confirm(t("ntcDelete")) && del.mutate(undefined)} disabled={del.isPending}>
              <Trash2 className="size-4" />
            </Button>
          )}
          {!n && <Button size="sm" variant="ghost" onClick={onDone}>{t("cancel")}</Button>}
          <Button size="sm" onClick={() => save.mutate(undefined, { onSuccess: () => onDone?.() })}
            disabled={save.isPending || !f.title.trim() || !f.text.trim()}>
            <Save className="size-4" />{t("save")}
          </Button>
        </span>
      </div>
    </div>
  );
}
