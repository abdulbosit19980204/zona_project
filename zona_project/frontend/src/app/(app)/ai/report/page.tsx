import type { Metadata } from "next";

import { ReportPage } from "@/components/aiusage/report";

export const metadata: Metadata = { title: "AI sarfi — hisobot" };

export default function Page() {
  return <ReportPage />;
}
