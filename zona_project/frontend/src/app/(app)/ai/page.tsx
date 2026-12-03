import type { Metadata } from "next";

import { AiUsageApp } from "@/components/aiusage/app";

export const metadata: Metadata = { title: "AI sarfi" };

export default function Page() {
  return <AiUsageApp />;
}
