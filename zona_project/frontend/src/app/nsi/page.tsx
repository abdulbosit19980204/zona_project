import type { Metadata, Viewport } from "next";
import { Suspense } from "react";

import { NsiRoot, NsiSkeleton } from "@/components/nsi/app";
import { I18nProvider } from "@/i18n/provider";

export const metadata: Metadata = { title: "NSI tozalash" };
export const viewport: Viewport = { width: "device-width", initialScale: 1, viewportFit: "cover" };

/** Mustaqil sahifa: «faqat NSI» loginlari platforma menyusisiz ishlaydi. */
export default function NsiPage() {
  return (
    <Suspense fallback={<NsiSkeleton />}>
      <I18nProvider><NsiRoot /></I18nProvider>
    </Suspense>
  );
}
