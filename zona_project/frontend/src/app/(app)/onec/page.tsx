import type { Metadata } from "next";

import { OneCSettings } from "@/components/views/onec";

export const metadata: Metadata = { title: "1C ulanishi" };

export default function OneCPage() {
  return <OneCSettings />;
}
