import { redirect } from "next/navigation";

/** Eski manzil (U2): PRBC ulanishi — Sozlamalar markazida. */
export default function PrbcSettingsPage() {
  redirect("/settings?s=prbc");
}
