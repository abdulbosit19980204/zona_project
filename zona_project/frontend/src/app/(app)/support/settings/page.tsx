import { redirect } from "next/navigation";

/** Eski manzil (U2): Support sozlamalari endi bitta «Sozlamalar» markazida — /settings?s=<yorliq>. */
export default async function Page({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const tab = (await searchParams).tab;
  const s = typeof tab === "string" && /^[a-z]+$/.test(tab) ? tab : "bots";
  redirect(`/settings?s=${s}`);
}
