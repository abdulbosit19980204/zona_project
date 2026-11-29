"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, ChevronsUpDown, type LucideIcon } from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Command, CommandEmpty, CommandInput, CommandItem, CommandList } from "@/components/ui/command";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { errorMessage } from "@/lib/api/client";
import { cn } from "@/lib/utils";

import { supportApi, type EntryStatus, type Mode, type MsgStatus } from "./api";
import { smartFilter } from "./smart-search";
import type { SKey, ST } from "./i18n";

export { fmtDate } from "@/components/qrdrive/common";

/** Uzun ro'yxatni bosqichma-bosqich chizish: avval `step` ta, pastdagi belgi ko'ringanda yana `step` ta.
 *  `reset` o'zgarsa (filtr, qidiruv) — boshidan. Qaytaradi: [ko'rsatiladigan son, pastdagi belgi uchun ref]. */
export function useStepper(total: number, reset: unknown, step = 60) {
  const [n, setN] = useState(step);
  const [key, setKey] = useState(reset);
  if (key !== reset) { setKey(reset); setN(step); }
  const [el, setEl] = useState<Element | null>(null);
  useEffect(() => {
    if (!el || n >= total || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) setN((x) => x + step); },
      { rootMargin: "600px" });
    io.observe(el);
    return () => io.disconnect();
  }, [el, n, total, step]);
  return [Math.min(n, total), setEl] as const;
}

/** Mas'ulni tanlash (xodim yoki jamoa). Bo'sh — mas'ul belgilanmagan. */
export function OwnerSelect({ value, onChange, t, disabled, className }: {
  value: number | null; onChange: (id: number | null) => void; t: ST; disabled?: boolean; className?: string;
}) {
  const owners = useQuery({ queryKey: ["support", "owners"], queryFn: supportApi.owners, staleTime: 5 * 60_000 });
  return (
    <select className={cn("h-8 max-w-full rounded-md border bg-background px-2 text-sm", className)} disabled={disabled}
      value={value ?? ""} onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)} aria-label={t("owner")}>
      <option value="">{t("ownerNone")}</option>
      {(owners.data ?? []).map((m) => (
        <option key={m.id} value={m.id}>{m.name}{m.telegram.length ? ` · @${m.telegram.slice(0, 2).join(" @")}` : ""}</option>
      ))}
    </select>
  );
}

const MSG_TONE: Record<MsgStatus, string> = {
  new: "border-primary/50 text-primary",
  answered: "border-success/50 text-success",
  drafted: "border-violet-500/50 text-violet-500",
  escalated: "border-warning/50 text-warning",
  ignored: "text-muted-foreground",
  closed: "text-muted-foreground",
};
const ENTRY_TONE: Record<EntryStatus, string> = {
  new: "border-primary/50 text-primary",
  review: "border-warning/50 text-warning",
  approved: "border-success/50 text-success",
  rejected: "border-destructive/50 text-destructive",
  archived: "text-muted-foreground",
};
const MODE_TONE: Record<Mode | "inherit", string> = {
  off: "text-muted-foreground",
  collect: "border-sky-500/50 text-sky-500",
  shadow: "border-violet-500/50 text-violet-500",
  live: "border-success/50 text-success",
  inherit: "text-muted-foreground",
};

export function MsgBadge({ status, t }: { status: MsgStatus; t: ST }) {
  return <Badge variant="outline" className={cn("font-normal", MSG_TONE[status])}>{t(`m_${status}` as SKey)}</Badge>;
}

export function EntryBadge({ status, t }: { status: EntryStatus; t: ST }) {
  return <Badge variant="outline" className={cn("font-normal", ENTRY_TONE[status])}>{t(`e_${status}` as SKey)}</Badge>;
}

export function ModeBadge({ mode, t }: { mode: Mode | "inherit"; t: ST }) {
  return <Badge variant="outline" className={cn("font-normal", MODE_TONE[mode])}>{t(`mode_${mode}` as SKey)}</Badge>;
}

export function stageLabel(stage: string, t: ST) {
  return stage ? t(`s_${stage}` as SKey) : "";
}

/** Mutatsiya: muvaffaqiyatda support so'rovlarini yangilaydi va xabar ko'rsatadi. */
/** Holat paneli (stats) — barcha support sahifalari, menyu sanoqlari va bosh panel bitta kesh: 60 s yangi hisoblanadi;
 *  davriy yangilashni faqat `poll` bergan bitta komponent (SupportShell) qiladi — bir nechta taymer so'rovni ko'paytirmaydi
 *  (A1, 30.11: bilim bazasida stats/ o'nlab marta). Yashirin tabda yangilanmaydi. */
export const STATS_KEY = ["support", "stats"] as const;
export function useSupportStats(opts?: { poll?: boolean; enabled?: boolean }) {
  return useQuery({ queryKey: STATS_KEY, queryFn: () => supportApi.stats(7), staleTime: 60_000,
    refetchInterval: opts?.poll ? 60_000 : false, enabled: opts?.enabled ?? true });
}

/** Guruhlar ro'yxati — kam o'zgaradi: 5 daqiqa yangi; davriy yangilash faqat Guruhlar sozlamasida (`poll`). */
export function useSupportGroups(opts?: { poll?: boolean }) {
  return useQuery({ queryKey: ["support", "groups"], queryFn: supportApi.groups, staleTime: 5 * 60_000,
    refetchInterval: opts?.poll ? 60_000 : false });
}

/** Mutatsiyadan keyin qayta so'ralmaydigan support kalitlari: fayllar (rasm / video eskizlari — o'zgarmaydi) va
 *  kam o'zgaradigan lug'atlar. Aks holda bilim bazasida bitta saqlash o'nlab media so'rovini qaytarardi. */
const KEEP_ON_MUTATE = new Set(["media", "media-full", "owners"]);

export function useSupportMutation<V, R>(fn: (v: V) => Promise<R>, success?: string | ((r: R) => string)) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: async (r) => {
      await qc.invalidateQueries({ queryKey: ["support"], predicate: (q) => !KEEP_ON_MUTATE.has(String(q.queryKey[1])) });
      if (success) toast.success(typeof success === "function" ? success(r) : success);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
}

/** Ko'p qatorli matn <-> ro'yxat. */
/** Davomiylik (soniyadan): 12 s · 3.5 daq · 1.6 soat · 2.1 kun — aniq va o'qilishi oson. */
export function fmtDur(t: ST, secs: number | null | undefined) {
  if (secs == null) return "—";
  if (secs < 60) return t("durS", { n: secs < 10 ? secs.toFixed(1).replace(/\.0$/, "") : Math.round(secs) });
  if (secs < 3600) return t("anMin", { n: +(secs / 60).toFixed(1) });
  if (secs < 86400) return t("wlHours", { n: +(secs / 3600).toFixed(1) });
  return t("durD", { n: +(secs / 86400).toFixed(1) });
}

export const lines = (s: string) => s.split("\n").map((x) => x.trim()).filter(Boolean);
export const unlines = (a: string[] | undefined) => (a ?? []).join("\n");

/* ------------------------------------------------------------------ dizayn bloklari */

/** Segmentli tanlov (filtr va ko'rinishlar uchun): ixcham, sanoq bilan, kichik ekranda gorizontal aylanadi. */
export function Segmented<T extends string>({ value, options, onChange, className, size = "md" }: {
  value: T; onChange: (v: T) => void; className?: string; size?: "sm" | "md";
  options: { value: T; label: ReactNode; count?: number; icon?: LucideIcon }[];
}) {
  return (
    <div role="tablist" className={cn("inline-flex max-w-full items-center gap-0.5 overflow-x-auto rounded-lg bg-muted p-0.5", className)}>
      {options.map((o) => {
        const on = o.value === value;
        return (
          <button key={o.value} type="button" role="tab" aria-selected={on} onClick={() => onChange(o.value)}
            className={cn("inline-flex shrink-0 items-center gap-1.5 rounded-md font-medium transition-all",
              size === "sm" ? "h-7 px-2.5 text-xs" : "h-8 px-3 text-sm",
              on ? "bg-background text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground")}>
            {o.icon && <o.icon className="size-3.5" />}
            {o.label}
            {o.count != null && o.count > 0 && (
              <span className={cn("rounded-full px-1.5 text-[10px] font-semibold tabular-nums leading-4",
                on ? "bg-primary text-primary-foreground" : "bg-foreground/10")}>{o.count}</span>
            )}
          </button>
        );
      })}
    </div>
  );
}

/** Sarlavhali panel: bir xil chegaralar, sarlavha satrida izoh va amallar. */
export function Panel({ title, hint, icon: Icon, actions, children, className, bodyClassName }: {
  title?: ReactNode; hint?: ReactNode; icon?: LucideIcon; actions?: ReactNode; children: ReactNode;
  className?: string; bodyClassName?: string;
}) {
  return (
    <section className={cn("overflow-hidden rounded-xl border bg-card shadow-xs", className)}>
      {(title || actions) && (
        <header className="flex items-start gap-3 border-b px-4 py-3">
          {Icon && <span className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-lg bg-primary/10 text-primary"><Icon className="size-4" /></span>}
          <div className="min-w-0 flex-1">
            {title && <h2 className="text-sm font-semibold leading-tight">{title}</h2>}
            {hint && <p className="mt-0.5 text-xs text-muted-foreground">{hint}</p>}
          </div>
          {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={cn("p-4", bodyClassName)}>{children}</div>
    </section>
  );
}

/** Kichik ko'rsatkich: yorliq, katta raqam, ixtiyoriy izoh. */
export function Metric({ label, value, hint, icon: Icon, tone }: {
  label: string; value: ReactNode; hint?: ReactNode; icon?: LucideIcon; tone?: "success" | "warning" | "primary";
}) {
  return (
    <div className="flex min-w-0 items-center gap-3 rounded-xl border bg-card px-3.5 py-3 shadow-xs">
      {Icon && (
        <span className={cn("grid size-9 shrink-0 place-items-center rounded-lg bg-muted text-muted-foreground",
          tone === "success" && "bg-success/10 text-success", tone === "warning" && "bg-warning/10 text-warning",
          tone === "primary" && "bg-primary/10 text-primary")}>
          <Icon className="size-4" />
        </span>
      )}
      <div className="min-w-0">
        <div className="truncate text-xs text-muted-foreground">{label}</div>
        <div className="text-lg font-semibold tabular-nums leading-tight">{value}</div>
        {hint && <div className="truncate text-[11px] text-muted-foreground">{hint}</div>}
      </div>
    </div>
  );
}

const AVATAR_TONES = ["bg-sky-500/15 text-sky-600", "bg-violet-500/15 text-violet-600", "bg-emerald-500/15 text-emerald-600",
  "bg-amber-500/15 text-amber-600", "bg-rose-500/15 text-rose-600", "bg-cyan-500/15 text-cyan-600", "bg-indigo-500/15 text-indigo-600"];

/** Ism bosh harflari bilan rangli avatar (rang ismdan doimiy hisoblanadi). */
export function Initials({ name, className }: { name: string; className?: string }) {
  const n = (name || "?").trim() || "?";
  const parts = n.split(/\s+/).filter(Boolean);
  const text = (parts.length > 1 ? parts[0][0] + parts[1][0] : n.slice(0, 2)).toUpperCase();
  let h = 0;
  for (const ch of n) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return (
    <span className={cn("grid size-9 shrink-0 place-items-center rounded-full text-xs font-semibold", AVATAR_TONES[h % AVATAR_TONES.length], className)}>
      {text}
    </span>
  );
}

/**
 * Smart qidiruvli tanlagich (barcha katta ro'yxatlar uchun): kirill/lotin, apostrof va imlo xatosiga chidamli,
 * eng mos variant birinchi. Uzun nomlar kesiladi (to'liq nomi — maslahatda).
 */
export function SearchPicker({ value, onChange, options, placeholder, searchPlaceholder, emptyText, hintId, hintLabel, className, disabled }: {
  value: string; onChange: (v: string) => void; options: { id: number | string; title: string; sub?: string }[];
  placeholder: string; searchPlaceholder: string; emptyText: string; hintId?: number | string | null; hintLabel?: string;
  className?: string; disabled?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const current = options.find((o) => String(o.id) === value);
  const shown = useMemo(() => smartFilter(options, q, (o) => `${o.title} ${o.sub ?? ""}`).slice(0, 200), [options, q]);
  return (
    <Popover open={open} onOpenChange={(v) => { setOpen(v); if (!v) setQ(""); }}>
      <PopoverTrigger asChild>
        <Button type="button" variant="outline" role="combobox" aria-expanded={open} title={current?.title} disabled={disabled}
          className={cn("h-9 min-w-0 justify-between gap-2 font-normal", !current && "text-muted-foreground", className)}>
          <span className="truncate">{current?.title ?? placeholder}</span>
          <ChevronsUpDown className="size-4 shrink-0 opacity-50" />
        </Button>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-[min(32rem,calc(100vw-2rem))] p-0">
        <Command shouldFilter={false}>
          <CommandInput placeholder={searchPlaceholder} value={q} onValueChange={setQ} />
          <CommandList className="max-h-80">
            <CommandEmpty>{emptyText}</CommandEmpty>
            {shown.map((o) => (
              <CommandItem key={o.id} value={String(o.id)} onSelect={() => { onChange(String(o.id)); setOpen(false); setQ(""); }}
                className="items-start gap-2">
                <Check className={cn("mt-0.5 size-4 shrink-0", String(o.id) === value ? "opacity-100" : "opacity-0")} />
                <span className="min-w-0 flex-1">
                  <span className="block leading-snug">{o.title}</span>
                  {o.sub && <span className="block truncate text-xs text-muted-foreground">{o.sub}</span>}
                </span>
                {hintId != null && String(hintId) === String(o.id) && hintLabel && (
                  <Badge variant="outline" className="shrink-0 border-primary/40 font-normal text-primary">{hintLabel}</Badge>
                )}
              </CommandItem>
            ))}
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  );
}

/** Bilim bazasidagi javobni tanlash (SearchPicker). */
export const EntryPicker = SearchPicker;
