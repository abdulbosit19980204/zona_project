/** Agent o'z-o'zini tekshiruvi (1.3.1+): qurilmadan sarf nega kelmayotgani. Kalit — o'zbekcha matn, t() bilan tarjima qilinadi. */
export interface Diag {
  stage?: string; ps?: string; os?: string; culture?: string; claude_dir?: boolean; claude_json?: boolean; oauth?: boolean; config_dir?: boolean;
  jsonl?: number; mb?: number; prev_sent?: string; prev_error?: string; error?: string; scan_error?: string; partial?: boolean;
  long?: number; desk?: number; desk_roots?: number; desktop_account?: string;  // 1.4.x: uzun yo'lli loglar, desktop sessiyalari, desktop akkaunti
}

export function diagIssue(d?: Diag | null): { key: string; vars?: Record<string, string | number> } | null {
  if (!d) return null;
  if (d.stage === "crash" || d.error) return { key: "Agent xatosi: {e}", vars: { e: d.error || "" } };
  if (d.claude_dir === false) return { key: "Bu foydalanuvchida Claude Code ishlatilmagan" };
  if ((d.claude_json === false || d.oauth === false) && d.desktop_account)
    return { key: "Faqat Claude desktop ilovasi ({a}) — Claude Code'ga kirilmagan; foiz desktop'dan keladi", vars: { a: d.desktop_account } };
  if (d.claude_json === false || d.oauth === false) return { key: "Claude Code'ga akkaunt bilan kirilmagan" };
  if (!d.jsonl) return { key: "Claude Code loglari hali yo'q" };
  if (d.scan_error) return { key: "Loglarning bir qismi o'qilmadi: {e}", vars: { e: d.scan_error } };
  if (d.partial) return { key: "Loglar katta — bir necha safarda o'qilmoqda ({mb} MB)", vars: { mb: d.mb ?? 0 } };
  return null;
}
