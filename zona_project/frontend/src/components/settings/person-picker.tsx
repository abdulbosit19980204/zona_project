"use client";

import { useQuery } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api/client";
import type { PersonCard } from "@/lib/api/types";

interface PersonRow extends PersonCard {
  agent_code?: string;
}

/** HR2: PRBC kadrini tanlash (qidiruv: ism, tabel, telefon, bo'lim) — `prbc.Person` ro'yxatidan. */
export function PersonPicker({ value, card, onChange }: { value: number | null; card?: PersonCard | null; onChange: (id: number | null, card: PersonCard | null) => void }) {
  const t = useTranslations("settings");
  const [q, setQ] = useState("");
  const [debounced, setDebounced] = useState("");
  useEffect(() => {
    const h = setTimeout(() => setDebounced(q.trim()), 300);
    return () => clearTimeout(h);
  }, [q]);
  const list = useQuery({
    queryKey: ["prbc", "people", "pick", debounced],
    queryFn: async () => (await api.get<{ items: PersonRow[] }>("prbc/people/", { params: { q: debounced, page: 1 } })).data.items.slice(0, 8),
    enabled: debounced.length >= 2,
  });
  return (
    <div className="grid gap-1.5">
      <div className="text-sm font-medium">{t("hrPerson")}</div>
      {value && card ? (
        <div className="flex items-center justify-between gap-2 rounded-lg border p-2 text-sm">
          <div>
            <div className="font-medium">{card.full_name} {card.status === "left" && <Badge variant="destructive" className="ml-1">{t("hrLeft")}</Badge>}</div>
            <div className="text-xs text-muted-foreground">{[card.position, card.department, card.tab_number && `№ ${card.tab_number}`, card.phone].filter(Boolean).join(" · ")}</div>
          </div>
          <button type="button" className="text-xs text-muted-foreground underline" onClick={() => onChange(null, null)}>{t("hrUnlink")}</button>
        </div>
      ) : (
        <>
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("hrSearch")} />
          {debounced.length >= 2 && (
            <div className="max-h-56 overflow-auto rounded-lg border">
              {(list.data ?? []).map((p) => (
                <button key={p.id} type="button" className="block w-full border-b px-2 py-1.5 text-left text-sm last:border-0 hover:bg-muted"
                  onClick={() => { onChange(p.id, p); setQ(""); }}>
                  <span className="font-medium">{p.full_name}</span>{p.status === "left" && <Badge variant="destructive" className="ml-1">{t("hrLeft")}</Badge>}
                  <span className="block text-xs text-muted-foreground">{[p.position, p.department, p.tab_number && `№ ${p.tab_number}`, p.phone].filter(Boolean).join(" · ")}</span>
                </button>
              ))}
              {list.data && list.data.length === 0 && <div className="px-2 py-1.5 text-xs text-muted-foreground">{t("hrNotFound")}</div>}
            </div>
          )}
        </>
      )}
      <p className="text-[11px] text-muted-foreground">{t("hrHint")}</p>
    </div>
  );
}
