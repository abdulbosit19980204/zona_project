import type { Metadata } from "next";
import { Suspense } from "react";

import { RegisterScreen } from "@/components/aiusage/standalone";

export const metadata: Metadata = { title: "Ro'yxatdan o'tish" };

export default function RegisterPage() {
  return (
    <Suspense fallback={<div className="h-full canvas-grid" />}>
      <RegisterScreen />
    </Suspense>
  );
}
