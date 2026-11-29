import { redirect } from "next/navigation";

/** Eski manzil (U2): 1C ulanishi — Sozlamalar markazida. */
export default function OneCPage() {
  redirect("/settings?s=onec");
}
