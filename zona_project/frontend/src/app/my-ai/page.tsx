import type { Metadata, Viewport } from "next";
import { Suspense } from "react";

import { MyAiRoot } from "@/components/aiusage/standalone";
import { Skeleton } from "@/components/ui/skeleton";

export const metadata: Metadata = { title: "Mening AI sarfim" };
export const viewport: Viewport = { width: "device-width", initialScale: 1, viewportFit: "cover" };

/** Mustaqil sahifa: ro'yxatdan o'tgan xodim faqat o'z qurilmalari sarfini ko'radi (platforma menyusisiz). */
export default function MyAiPage() {
  return (
    <Suspense fallback={<Skeleton className="m-6 h-96" />}>
      <MyAiRoot />
    </Suspense>
  );
}
