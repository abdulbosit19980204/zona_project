import { format } from "date-fns";

/** Yagona formatlar (U4). Sana va vaqt: «dd.mm HH:MM» (joriy yil), boshqa yil — «dd.mm.yyyy HH:MM»; sana — «dd.mm.yyyy». */
export function fmtDT(v: string | number | Date | null | undefined): string {
  if (v == null || v === "") return "—";
  const d = new Date(v);
  if (Number.isNaN(+d)) return "—";
  return format(d, d.getFullYear() === new Date().getFullYear() ? "dd.MM HH:mm" : "dd.MM.yyyy HH:mm");
}

export function fmtD(v: string | number | Date | null | undefined): string {
  if (v == null || v === "") return "—";
  const d = new Date(v);
  return Number.isNaN(+d) ? "—" : format(d, "dd.MM.yyyy");
}

/** Son: «12 345» (bo'linmaydigan bo'sh joy bilan guruhlash — qatorga bo'linmaydi), kasr — ko'pi bilan `digits` belgi. */
export function fmtNum(n: number | null | undefined, digits = 0): string {
  if (n == null || Number.isNaN(n)) return "—";
  return n.toLocaleString("ru-RU", { maximumFractionDigits: digits });
}

/** Kun (API'dan «YYYY-MM-DD») -> «dd.mm.yyyy», vaqt zonasiga bog'liq emas. */
export function fmtDay(iso: string | null | undefined): string {
  return iso && /^\d{4}-\d{2}-\d{2}/.test(iso) ? `${iso.slice(8, 10)}.${iso.slice(5, 7)}.${iso.slice(0, 4)}` : "—";
}
