"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { api, errorMessage } from "@/lib/api/client";
import type { PersonCard } from "@/lib/api/types";

/** HR2: bizdagi yozuv turi — Mas'uliyat a'zosi, inventar xodimi, support kontakti. */
export type HrTarget = "member" | "inv_employee" | "tg_user";

export interface HrLabels {
  title: string; search: string; unlink: string; change: string; cancel: string; left: string; none: string; notFound: string;
  hint: string; manual: string; linked: string; taken: (label: string) => string; move: (label: string) => string;
  fields: Record<string, string>;
}

interface HrState { person: PersonCard | null; manual: string[]; fields: string[]; values?: Record<string, string>; can_edit?: boolean }
export type HrCards = Record<string, PersonCard>;

/** HR3: ro'yxatlar uchun {yozuv id: kadr kartasi} — kadr ma'lumoti va bo'shagan belgisi bir manbadan (prbc.Person). Ruxsat yo'q — bo'sh. */
export function useHrCards(target: HrTarget) {
  return useQuery({
    queryKey: ["hr", "cards", target],
    queryFn: async () => (await api.get<{ items: HrCards }>("hr/cards/", { params: { target } })).data.items,
    staleTime: 5 * 60_000, retry: false,
  });
}

/** HR3: bo'shagan kadr belgisi (sana bilan). */
export function HrLeftBadge({ card, label }: { card?: PersonCard | null; label: string }) {
  if (!card || card.status !== "left") return null;
  const d = card.left_on ? ` ${card.left_on.slice(8, 10)}.${card.left_on.slice(5, 7)}.${card.left_on.slice(0, 4)}` : "";
  return <LeftBadge text={label + d} />;
}
type HrRow = PersonCard & { taken: { id: number; label: string } | null };

/** Panel (next-intl) uchun matnlar. Inventar sahifasi o'z tarjimasi bilan HrLabels beradi. */
export function useHrLabels(): HrLabels {
  const t = useTranslations("settings");
  return {
    title: t("hrPerson"), search: t("hrSearch"), unlink: t("hrUnlink"), change: t("hrChange"), cancel: t("hrCancel"), left: t("hrLeft"),
    none: t("hrNone"), notFound: t("hrNotFound"), hint: t("hrLinkHint"), manual: t("hrManual"), linked: t("hrLinked"),
    taken: (label) => t("hrTaken", { label }), move: (label) => t("hrMove", { label }),
    fields: { role: t("hrFPosition"), position: t("hrFPosition"), phone: t("hrFPhone"), email: "Email", department: t("hrFDepartment"),
      full_name: t("hrFName"), real_name: t("hrFName") },
  };
}

function line(p: PersonCard) {
  return [p.position, p.department, p.tab_number && `№ ${p.tab_number}`, p.phone].filter(Boolean).join(" · ");
}

function LeftBadge({ text }: { text: string }) {
  return <span className="ml-1 rounded bg-destructive/10 px-1.5 py-0.5 text-[11px] font-medium text-destructive">{text}</span>;
}

/** HR2: yozuvni PRBC kadriga bog'lash — qidiruv (ism, tabel, telefon, bo'lim; holati ko'rinadi), bog'langan kadr kartasi, uzish.
 *  Bog'langanda maydonlar kadrdan yoziladi (onFilled — formadagi qiymatlarni yangilash uchun). */
export function HrLink({ target, id, labels, onFilled, compact, readOnly, autoEdit, onClose }: {
  target: HrTarget; id: number; labels: HrLabels; onFilled?: (values: Record<string, string>) => void; compact?: boolean; readOnly?: boolean;
  /** jadval katagida: darhol qidiruv ochiladi, tugagach / bekor qilinganda onClose */
  autoEdit?: boolean; onClose?: () => void;
}) {
  const qc = useQueryClient();
  const key = ["hr", "link", target, id];
  const st = useQuery({ queryKey: key, queryFn: async () => (await api.get<HrState>("hr/link/", { params: { target, id } })).data });
  const [editing, setEditingState] = useState(!!autoEdit);
  const setEditing = (v: boolean) => {
    setEditingState(v);
    if (!v) onClose?.();
  };
  const [q, setQ] = useState("");
  const [debounced, setDebounced] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const h = setTimeout(() => setDebounced(q.trim()), 300);
    return () => clearTimeout(h);
  }, [q]);
  const list = useQuery({
    queryKey: ["hr", "people", target, debounced],
    queryFn: async () => (await api.get<{ items: HrRow[] }>("hr/people/", { params: { q: debounced, target } })).data.items,
    enabled: editing && debounced.length >= 2,
  });

  const send = async (person: number | null, move = false): Promise<void> => {
    setBusy(true);
    try {
      const r = (await api.post<HrState>("hr/link/", { target, id, person, move })).data;
      qc.setQueryData(key, r);
      qc.invalidateQueries({ queryKey: ["hr", "cards", target] });
      if (r.values && person) onFilled?.(r.values);
      toast.success(labels.linked);
      setEditing(false);
      setQ("");
    } catch (e) {
      const taken = (e as { response?: { status?: number; data?: { taken?: string } } }).response;
      if (taken?.status === 409 && taken.data?.taken && confirm(labels.move(taken.data.taken))) {
        setBusy(false);
        return send(person, true);
      }
      toast.error(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const p = st.data?.person;
  const locked = readOnly || st.data?.can_edit === false;
  const manual = (st.data?.manual ?? []).map((f) => labels.fields[f] ?? f);
  return (
    <div className="grid gap-1.5">
      {!compact && <div className="text-sm font-medium">{labels.title}</div>}
      {!editing ? (
        <div className={compact ? "flex items-start justify-between gap-2" : "flex items-start justify-between gap-2 rounded-lg border p-2"}>
          {p ? (
            <div className="min-w-0 text-sm">
              <div className="font-medium">{p.full_name}{p.status === "left" && <LeftBadge text={labels.left} />}</div>
              <div className="truncate text-xs text-muted-foreground">{line(p)}</div>
              {manual.length > 0 && <div className="text-[11px] text-muted-foreground">{labels.manual}: {manual.join(", ")}</div>}
            </div>
          ) : <span className="text-xs text-muted-foreground">{st.isLoading ? "…" : labels.none}</span>}
          {!locked && (
            <div className="flex shrink-0 gap-2">
              <button type="button" className="text-xs text-primary underline" onClick={() => setEditing(true)}>{labels.change}</button>
              {p && <button type="button" className="text-xs text-muted-foreground underline" disabled={busy} onClick={() => send(null)}>{labels.unlink}</button>}
            </div>
          )}
        </div>
      ) : (
        <div className="grid gap-1.5">
          <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder={labels.search}
            className="h-9 w-full rounded-md border bg-background px-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring" />
          {debounced.length >= 2 && (
            <div className="max-h-56 overflow-auto rounded-lg border">
              {(list.data ?? []).map((r) => (
                <button key={r.id} type="button" disabled={busy} className="block w-full border-b px-2 py-1.5 text-left text-sm last:border-0 hover:bg-muted"
                  onClick={() => send(r.id)}>
                  <span className="font-medium">{r.full_name}</span>{r.status === "left" && <LeftBadge text={labels.left} />}
                  <span className="block text-xs text-muted-foreground">{line(r)}</span>
                  {r.taken && r.taken.id !== id && <span className="block text-[11px] text-warning">{labels.taken(r.taken.label)}</span>}
                </button>
              ))}
              {list.data && list.data.length === 0 && <div className="px-2 py-1.5 text-xs text-muted-foreground">{labels.notFound}</div>}
            </div>
          )}
          <button type="button" className="justify-self-start text-xs text-muted-foreground underline" onClick={() => setEditing(false)}>{labels.cancel}</button>
        </div>
      )}
      {!compact && <p className="text-[11px] text-muted-foreground">{labels.hint}</p>}
    </div>
  );
}
