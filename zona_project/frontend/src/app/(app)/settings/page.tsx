import type { Metadata } from "next";

import { SettingsHub } from "@/components/settings/hub";

export const metadata: Metadata = { title: "Sozlamalar" };

/** Bitta «Sozlamalar» markazi (U2): bot va guruhlar, AI, PRBC, 1C, avtomatik amallar, mas'ullar, ish vaqti, foydalanuvchilar. */
export default function SettingsPage() {
  return <SettingsHub />;
}
