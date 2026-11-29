/** PRBC vazifa holati interfeys tilida (U5): toifa (new / in_progress / done / cancelled) bo'yicha; noma'lum — xom nom
 *  (PRBC'dagi «New / In Progress / Done» o'zbek interfeysida inglizcha ko'rinmasin). Xom nom — title (sichqoncha ustida). */
export function statusLabel(t: { (k: string): string; has: (k: string) => boolean }, x: { status?: string; category?: string }) {
  return x.category && t.has(`st_${x.category}`) ? t(`st_${x.category}`) : x.status || "—";
}
