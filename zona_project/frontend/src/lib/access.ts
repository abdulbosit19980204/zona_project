/**
 * Modullarga kirish (backend zona.modules): har foydalanuvchiga har modul alohida — ko'rish / tahrirlash / to'liq.
 * Berilmagan modul — yopiq (menyuda yo'q, sahifasi ochilmaydi, API 403). Administrator — hamma joyda to'liq.
 */
import type { Me, Permissions } from "@/lib/api/types";

export type Level = "view" | "edit" | "full";
export const LEVELS: Level[] = ["view", "edit", "full"];
export const ACCESS_MODULES = ["zona", "support", "prbc", "inventory", "nsi", "qrdrive", "aiusage"] as const;
export type AccessModule = (typeof ACCESS_MODULES)[number];
const RANK: Record<string, number> = { view: 1, edit: 2, full: 3 };

type MeLike = Pick<Me, "can" | "access" | "is_admin" | "role"> | null | undefined;

/** Sahifa qaysi modulga tegishli (huquq uchun). null — umumiy sahifa (sozlamalar, qo'llanma). */
export function accessModuleOf(pathname: string): AccessModule | null {
  const p = pathname || "/";
  const under = (base: string) => p === base || p.startsWith(base + "/");
  if (under("/prbc")) return "prbc";
  if (p === "/" || under("/support") || under("/onec")) return "support";
  if (under("/ai") || under("/my-ai")) return "aiusage";
  if (under("/inv") || under("/inventory")) return "inventory";
  if (under("/nsi")) return "nsi";
  if (under("/qr")) return "qrdrive";
  if (under("/settings") || under("/docs") || under("/login") || under("/ack")) return null;
  return "zona";
}

export function levelOf(me: MeLike, key: AccessModule): Level | null {
  if (!me) return null;
  if (me.is_admin || me.role === "admin") return "full";
  if (!me.access) return "full"; // eski backend javobi — cheklov ma'lumoti yo'q
  return (me.access[key] as Level | null | undefined) ?? null;
}

export function rankOf(me: MeLike, key: AccessModule): number {
  return RANK[levelOf(me, key) ?? ""] ?? 0;
}

/** Joriy sahifa moduli bo'yicha huquq: tahrirlash — «tahrirlash» va yuqori, admin — «to'liq». Sozlamalar — butun tizim administratori. */
export function canOn(me: MeLike, pathname: string): Permissions {
  if (!me) return { edit: false, admin: false };
  const key = accessModuleOf(pathname);
  if (key === null) return { edit: me.can?.edit ?? false, admin: !!(me.is_admin ?? me.can?.admin) };
  const r = rankOf(me, key);
  return { edit: r >= 2, admin: r >= 3 };
}

/** Foydalanuvchi ochishi mumkin bo'lgan birinchi sahifa (ruxsat yo'q sahifadan qaytarish uchun). null — hech qaysi modul berilmagan. */
export function landingOf(me: MeLike): string | null {
  if (!me) return null;
  if (rankOf(me, "support")) return "/";
  if (rankOf(me, "zona")) return "/zona";
  if (rankOf(me, "prbc")) return "/prbc";
  if (rankOf(me, "aiusage") >= 3) return "/ai";
  if (rankOf(me, "inventory")) return "/inventory";
  if (rankOf(me, "nsi")) return "/nsi";
  if (rankOf(me, "aiusage")) return "/my-ai";
  if (rankOf(me, "qrdrive")) return "/qr";
  return null;
}

/** Ilova qobig'i (chap menyu) kerakmi: ichki modullardan biri ochiq bo'lsa — ha; faqat mustaqil sahifali modul — yo'q. */
export function needsShell(me: MeLike): boolean {
  return !!me && (rankOf(me, "support") > 0 || rankOf(me, "zona") > 0 || rankOf(me, "prbc") > 0
    || rankOf(me, "aiusage") >= 3 || rankOf(me, "qrdrive") > 0);
}
