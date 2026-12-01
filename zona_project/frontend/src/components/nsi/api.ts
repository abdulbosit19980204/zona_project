/** NSI tozalash API (/api/nsi/...). */
import { api } from "@/lib/api/client";

export type Section = "goods_star" | "goods_supp" | "goods_dms" | "dup_star" | "dup_supp" | "dup_food" | "dup_nonfood" | "merged_star" | "merged_supp" | "units_pairs" | "units_nx" | "wh";
export type Status = "open" | "done" | "later" | "recheck";
export type Level = "manager" | "editor" | "viewer";
export interface Counts { total: number; open: number; done: number; later: number; recheck: number; need: number; cards: number }
export interface Boot {
  me: { id: number; name: string; level: Level; sections: Section[]; edit: Section[]; restricted: boolean; acked: boolean };
  warning: { version: number; uz: string; ru: string };
  counts: Record<Section, Counts>;
  today: number;
}
export interface DupCard { code: string; name: string; row: number; unit: string; stock: number; moved: string; suggest: boolean; plu: string; brand: string; art?: string; dms_art?: string }
export interface Answer {
  code?: string; name?: string; main?: string; out?: string[]; added?: string[]; names?: Record<string, string>; base?: string; coef?: number | Record<string, number>;
  dest?: string; wh?: string; dep?: string; by_group?: number;
}
export type Data = Record<string, string | number | boolean | null | undefined> & { cards?: never };
export interface Item {
  id: number; section: Section; key: string; title: string; brand: string; issue: string; need: boolean; weight: number; cards: number; status: Status;
  verdict: string; answer: Answer; comment: string; version: number; by: string; at: string | null;
  data: Record<string, unknown>;
}
export interface Hist {
  id: number; at: string; by: string; uid: number | null; action: string; before: Snap; after: Snap; undone: boolean; bulk: string; section: Section;
  item?: { id: number; key: string; title: string };
}
export interface Snap { status?: Status; verdict?: string; answer?: Answer; comment?: string }
export interface Related { type: "dup" | "nx" | "merged"; section: Section; id: number; title: string; status: Status; n: number }
export interface Detail extends Item { related: Related[]; history: Hist[] }
export interface Page<T> { count: number; page: number; size: number; results: T[] }
export interface Facets {
  counts: Counts; brands: { brand: string; n: number; done: number }[]; issues: { issue: string; n: number; done: number }[];
  verdicts: { verdict: string; n: number }[];
}
export interface RefRow { kind: string; code: string; name: string; art?: string; unit?: string; base?: string }
export interface Person {
  id: number; name: string; level: Level | null; sections: Section[]; decisions: number; single: number; done: number; today: number; week: number;
  undone: number; per_day: number; last: string | null;
}
export interface Stats {
  counts: Record<Section, Counts>; left: number; speed: number; forecast_days: number | null; daily: { d: string; n: number }[]; people: Person[];
  issues: { section: Section; issue: string; n: number; done: number }[];
}
export interface ImportReport {
  kind: string; filename: string; token: string; warnings: string[]; applied: boolean;
  sections: Record<string, { rows: number; new: number; changed: number; recheck: number; missing: number; decisions: number }>;
}
export interface BatchRow { id: number; kind: string; filename: string; at: string; by: string }
export interface AccessRow {
  id: number; user_id: number; username: string; name: string; first_name: string; last_name: string; level: Level; sections: Section[]; note: string;
  active: boolean; last_login: string | null; ack_at: string | null; password?: string | null;
}
export type Filters = { status: string; issue: string; brand: string; q: string; order: string; stock: string; mine: string };

const B = "nsi/";
const get = async <T>(url: string, params?: object) => (await api.get<T>(B + url, { params })).data;
const post = async <T>(url: string, body?: unknown) => (await api.post<T>(B + url, body)).data;

export const nsi = {
  boot: () => get<Boot>("bootstrap/"),
  ack: (version: number) => post<{ ok: boolean }>("ack/", { version, agree: true }),
  items: (s: Section, f: Filters, page: number) =>
    get<Page<Item>>(`s/${s}/`, { ...Object.fromEntries(Object.entries(f).filter(([, v]) => v)), page, size: 50 }),
  facets: (s: Section) => get<Facets>(`s/${s}/facets/`),
  item: (id: number) => get<Detail>(`items/${id}/`),
  decide: (it: Item, verdict: string, answer: Answer, comment: string) =>
    post<{ item: Item; history: number | null }>(`items/${it.id}/decide/`, { verdict, answer, comment, version: it.version }),
  bulk: (s: Section, verdict: string, items: Item[]) =>
    post<{ ok: number; skipped_count: number; skipped: { id: number; why: string }[]; bulk: string }>(`s/${s}/bulk/`,
      { verdict, items: items.map((i) => ({ id: i.id, version: i.version })) }),
  undo: (body: { history?: number; bulk?: string }) => post<{ ok: number; skipped: number }>("undo/", body),
  lookup: (kind: string, q: string, base = "") => get<RefRow[]>("lookup/", { kind, q, base }),
  history: (params: object) => get<Page<Hist>>("history/", params),
  stats: (section?: string) => get<Stats>("stats/", section ? { section } : undefined),
  batches: () => get<BatchRow[]>("batches/"),
  check: async (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return (await api.post<ImportReport>(B + "import/", fd, { headers: { "Content-Type": "multipart/form-data" } })).data;
  },
  apply: (token: string, filename: string) => post<ImportReport>("import/", { token, filename }),
  export: async (kind: string, what: "export" | "original" = "export") => {
    const r = await api.get<Blob>(`${B}${what}/${kind}/`, { responseType: "blob" });
    const cd = String(r.headers["content-disposition"] ?? "");
    const m = /filename\*=utf-8''([^;]+)/i.exec(cd) ?? /filename="?([^";]+)/i.exec(cd);
    const url = URL.createObjectURL(r.data);
    const a = document.createElement("a");
    a.href = url;
    a.download = m ? decodeURIComponent(m[1]) : `${kind}.xlsx`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
  },
  users: () => get<AccessRow[]>("users/"),
  addUser: (body: object) => post<AccessRow>("users/", body),
  patchUser: async (id: number, body: object) => (await api.patch<AccessRow>(`${B}users/${id}/`, body)).data,
  delUser: async (id: number) => { await api.delete(`${B}users/${id}/`); },
};
