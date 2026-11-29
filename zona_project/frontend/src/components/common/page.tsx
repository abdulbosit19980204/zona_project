import { CircleAlert, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { Card } from "@/components/ui/card";
import { fmtNum } from "@/lib/format";
import { cn } from "@/lib/utils";

/** Sahifa konteyneri: aylantiriladigan, bir xil chekinishlar (telefonda 16 px, kompyuterda 32 px). */
export function Page({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("h-full overflow-y-auto px-4 py-5 sm:px-6 lg:px-8", className)}>{children}</div>;
}

/** Yagona sahifa sarlavhasi (U3) — hamma modulda bir xil: sarlavha (20 px), bir qatorli tavsif (telefonda 2 qator,
 *  to'liq matn — sichqoncha ustida), o'ngda amallar (joy yetmasa — keyingi qatorga), ixtiyoriy yorliqlar qatori. */
export function PageHeader({ title, description, actions, tabs, className }: {
  title: string; description?: string; actions?: ReactNode; tabs?: ReactNode; className?: string;
}) {
  return (
    <div className={cn("mb-5", className)}>
      <div className="flex min-h-11 flex-wrap items-center gap-x-4 gap-y-2">
        <div className="min-w-0 flex-1 basis-64">
          <h1 className="truncate text-xl font-semibold leading-tight tracking-tight">{title}</h1>
          {description && (
            <p className="mt-0.5 line-clamp-2 max-w-4xl text-sm text-muted-foreground sm:line-clamp-1" title={description}>{description}</p>
          )}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
      {tabs && <div className="mt-3">{tabs}</div>}
    </div>
  );
}

export function SectionTitle({ children, actions }: { children: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-3 mt-8 flex items-center gap-3">
      <h2 className="text-[11px] font-semibold uppercase tracking-[0.12em] text-muted-foreground">{children}</h2>
      {actions && <div className="ml-auto">{actions}</div>}
    </div>
  );
}

/** Yagona KPI karta (U4): ikon + nom, katta raqam (rang ma'nosi: yashil / sariq / qizil), izoh (ko'pi bilan 2 qator). */
export function StatCard({ label, value, hint, icon: Icon, progress, tone = "default" }: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  icon?: LucideIcon;
  progress?: number;
  tone?: "default" | "warning" | "danger" | "success";
}) {
  return (
    <Card className="relative gap-0 overflow-hidden px-5 py-4">
      <div className="flex min-w-0 items-center gap-2 text-xs text-muted-foreground">
        {Icon && <Icon className="size-3.5 shrink-0" />}
        <span className="line-clamp-2" title={label}>{label}</span>
      </div>
      <div
        className={cn(
          "mt-2 font-mono text-2xl font-semibold tracking-tight",
          tone === "warning" && "text-warning",
          tone === "danger" && "text-destructive",
          tone === "success" && "text-success",
        )}
      >
        {typeof value === "number" ? fmtNum(value) : value}
      </div>
      {hint && <div className="mt-0.5 line-clamp-2 text-xs text-muted-foreground" title={typeof hint === "string" ? hint : undefined}>{hint}</div>}
      {progress !== undefined && (
        <div className="mt-3 h-1 overflow-hidden rounded-full bg-muted">
          <div className="h-full rounded-full bg-gradient-to-r from-primary to-violet" style={{ width: `${Math.round(progress * 100)}%` }} />
        </div>
      )}
    </Card>
  );
}

export function EmptyState({ icon: Icon, title, hint, action }: { icon?: LucideIcon; title: string; hint?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-xl border border-dashed px-6 py-12 text-center">
      {Icon && <Icon className="size-8 text-muted-foreground" />}
      <div className="font-medium">{title}</div>
      {hint && <p className="max-w-md text-sm text-muted-foreground">{hint}</p>}
      {action}
    </div>
  );
}

/** Xato holati (U4): qizil chegara, sabab va «Qayta urinish» — bo'sh holatdan (EmptyState) farqli ko'rinadi. */
export function ErrorState({ title, hint, onRetry, retryLabel }: { title: string; hint?: string; onRetry?: () => void; retryLabel?: string }) {
  return (
    <div role="alert" className="flex flex-col items-center justify-center gap-2 rounded-xl border border-destructive/40 bg-destructive/5 px-6 py-10 text-center">
      <CircleAlert className="size-7 text-destructive" />
      <div className="font-medium text-destructive">{title}</div>
      {hint && <p className="max-w-md text-sm text-muted-foreground">{hint}</p>}
      {onRetry && (
        <button type="button" onClick={onRetry} className="mt-1 rounded-md border px-3 py-1.5 text-sm font-medium hover:bg-muted">
          {retryLabel ?? "↻"}
        </button>
      )}
    </div>
  );
}
