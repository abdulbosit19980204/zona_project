"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { ArrowLeft, ChartColumn, ChevronRight, FileSpreadsheet, History, KeyRound, LayoutDashboard, LogOut, Menu, Moon, Package, Ruler, ShieldAlert, Split, Sparkles, Sun, Warehouse, type LucideIcon } from "lucide-react";
import { useTheme } from "next-themes";
import { useRouter, useSearchParams } from "next/navigation";
import { use, useEffect, useState, type ReactNode } from "react";
import { browser } from "react-dom";
import { toast } from "sonner";

import { EmptyState, ErrorState, Page } from "@/components/common/page";
import { Brand } from "@/components/layout/sidebar";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { errorMessage } from "@/lib/api/client";
import { authApi } from "@/lib/api/endpoints";
import { fmtNum } from "@/lib/format";
import { cn } from "@/lib/utils";
import { useAuth } from "@/stores/auth";
import { useUI } from "@/stores/ui";

import { AccessView, ExchangeView, HistoryView, StatsView } from "./admin";
import { nsi, type Boot, type Section } from "./api";
import { FILE_OF, GROUPS, LEVELS, SEC, groupOfSection, useLang, useT } from "./i18n";
import { useLive, useNsiLive } from "./live";
import { WarningStrip, WorkPage } from "./work";

const ICON: Record<string, LucideIcon> = { Birlashtirilganlar: Split, Tovarlar: Package, Dubllar: Sparkles, Birliklar: Ruler, Omborlar: Warehouse };
const TABS: { key: string; label: string; icon: LucideIcon; manager?: boolean }[] = [
  { key: "stats", label: "Analitika", icon: ChartColumn }, { key: "history", label: "Tarix", icon: History },
  { key: "exchange", label: "Import / Eksport", icon: FileSpreadsheet }, { key: "access", label: "Dostup", icon: KeyRound, manager: true },
];

function NavBtn({ active, icon: Icon, children, n, onClick }: { active: boolean; icon?: LucideIcon; children: ReactNode; n?: number; onClick: () => void }) {
  return (
    <button type="button" onClick={onClick} aria-current={active ? "page" : undefined}
      className={cn("relative flex h-11 w-full items-center gap-3 rounded-lg px-2.5 text-left text-sm text-muted-foreground transition-colors hover:bg-sidebar-accent hover:text-foreground md:h-9", active && "bg-sidebar-accent text-foreground")}>
      {active && <span className="absolute inset-y-1.5 left-0 w-0.5 rounded-full bg-primary" />}
      {Icon && <Icon className={cn("size-4 shrink-0", active && "text-primary")} />}
      <span className="truncate">{children}</span>
      {n !== undefined && <span className={cn("ml-auto font-mono text-[11px]", n === 0 ? "text-success" : "text-muted-foreground")}>{n === 0 ? "✓" : fmtNum(n)}</span>}
    </button>
  );
}

function Nav({ boot, tab, go }: { boot: Boot; tab: string; go: (t: string) => void }) {
  const t = useT();
  const router = useRouter();
  const qc = useQueryClient();
  const { resolvedTheme, setTheme } = useTheme();
  const lang = useLang();
  const setLocale = useUI((s) => s.setLocale);
  const logout = async () => {
    const r = useAuth.getState().refresh;
    if (r) await authApi.logout(r).catch(() => undefined);
    useAuth.getState().logout();
    qc.clear();
    router.replace("/login");
  };
  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex h-16 shrink-0 items-center border-b px-4"><Brand /></div>
      <nav className="flex-1 overflow-y-auto px-3 py-3">
        <NavBtn active={tab === ""} icon={LayoutDashboard} onClick={() => go("")}>{t("Umumiy")}</NavBtn>
        {GROUPS.map((g) => {
          const list = g.sections.filter((s) => boot.me.sections.includes(s));
          if (!list.length) return null;
          const Icon = ICON[g.key];
          return (
            <div key={g.key} className="mt-2">
              <div className="flex items-center gap-2 px-2.5 pb-1 pt-2 text-[10px] font-semibold uppercase tracking-[0.12em] text-muted-foreground/80"><Icon className="size-3.5" />{t(g.key)}<span className="ml-auto font-normal normal-case tracking-normal">{t(FILE_OF[g.key])}</span></div>
              <div className="ml-3 border-l pl-2">{list.map((s) => <NavBtn key={s} active={tab === s} n={boot.counts[s].total - boot.counts[s].done} onClick={() => go(s)}>{SEC[s]}</NavBtn>)}</div>
            </div>
          );
        })}
        <div className="mt-2 px-2.5 pb-1 pt-2 text-[10px] font-semibold uppercase tracking-[0.12em] text-muted-foreground/80">{t("Tahlil")}</div>
        {TABS.filter((x) => !x.manager || boot.me.level === "manager").map((x) => <NavBtn key={x.key} active={tab === x.key} icon={x.icon} onClick={() => go(x.key)}>{t(x.label)}</NavBtn>)}
      </nav>
      <div className="shrink-0 border-t p-3">
        {!boot.me.restricted && <NavBtn active={false} icon={ArrowLeft} onClick={() => router.push("/")}>{t("Platformaga qaytish")}</NavBtn>}
        <div className="mt-1 flex items-center gap-2 px-2.5">
          <div className="min-w-0 flex-1"><div className="truncate text-sm font-medium">{boot.me.name}</div><div className="truncate text-xs text-muted-foreground">{t(LEVELS[boot.me.level])}</div></div>
          <Button variant="ghost" size="icon" className="size-10 md:size-8" onClick={() => setLocale(lang === "ru" ? "uz" : "ru")} aria-label={t("Til")}><span className="text-xs font-semibold">{lang === "ru" ? "UZ" : "RU"}</span></Button>
          <Button variant="ghost" size="icon" className="size-10 md:size-8" onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")} aria-label={t("Mavzu")}><Sun className="hidden dark:block" /><Moon className="dark:hidden" /></Button>
          <Button variant="ghost" size="icon" className="size-10 md:size-8" onClick={() => void logout()} aria-label={t("Chiqish")}><LogOut /></Button>
        </div>
      </div>
    </div>
  );
}

function LiveDot() {
  const t = useT();
  const s = useLive((x) => x.status);
  return (
    <span className="inline-flex items-center gap-1.5 text-xs text-muted-foreground" role="status">
      <span className={cn("size-2 rounded-full", s === "live" ? "bg-success" : s === "connecting" ? "animate-pulse bg-warning" : "bg-destructive")} />
      {t(s === "live" ? "Jonli" : s === "connecting" ? "Ulanmoqda" : "Aloqa yo'q")}
    </span>
  );
}

/** Birinchi kirish: javobgarlik ogohlantirishi. Rozilik serverda saqlanadi; usiz qaror qabul qilinmaydi. */
function AckGate({ boot }: { boot: Boot }) {
  const t = useT();
  const lang = useLang();
  const qc = useQueryClient();
  const [ok, setOk] = useState(false);
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    setBusy(true);
    try {
      await nsi.ack(boot.warning.version);
      await qc.invalidateQueries({ queryKey: ["nsi", "boot"] });
    } catch (e) {
      toast.error(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="canvas-grid grid h-full place-items-center overflow-y-auto p-4">
      <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} className="w-full max-w-lg">
        <Card className="gap-5 p-6 sm:p-8">
          <span className="grid size-12 place-items-center rounded-2xl bg-warning/15 text-warning"><ShieldAlert className="size-6" /></span>
          <h1 className="text-xl font-semibold">{t("Javobgarlik haqida ogohlantirish")}</h1>
          <p className="text-[15px] leading-relaxed">{boot.warning[lang]}</p>
          <p className="border-t pt-4 text-sm leading-relaxed text-muted-foreground">{boot.warning[lang === "ru" ? "uz" : "ru"]}</p>
          <label className="flex cursor-pointer items-start gap-3 rounded-xl border p-4 text-sm"><Checkbox checked={ok} onCheckedChange={(v) => setOk(v === true)} className="mt-0.5" />{t("O'qidim va javobgarlikni qabul qilaman")}</label>
          <Button className="h-12" disabled={!ok || busy} onClick={() => void submit()}>{t("Ishni boshlash")}</Button>
        </Card>
      </motion.div>
    </div>
  );
}

function Home({ boot, go }: { boot: Boot; go: (t: string) => void }) {
  const t = useT();
  const mine = boot.me.sections;
  const total = mine.reduce((a, s) => a + boot.counts[s].total, 0);
  const done = mine.reduce((a, s) => a + boot.counts[s].done, 0);
  if (!mine.length) return <EmptyState icon={KeyRound} title={t("Sizga hali bo'lim biriktirilmagan")} />;
  return (
    <div className="mx-auto w-full max-w-6xl">
      <div className="mb-4 flex flex-wrap items-end gap-4">
        <div className="min-w-0 flex-1"><h1 className="text-xl font-semibold tracking-tight">{t("Salom, {n}", { n: boot.me.name })}</h1><p className="text-sm text-muted-foreground">{t("Bo'limni tanlang va davom eting")}</p></div>
        <div className="text-right"><div className="font-mono text-2xl font-semibold">{fmtNum(done)} <span className="text-base text-muted-foreground">/ {fmtNum(total)}</span></div><div className="text-xs text-muted-foreground">{t("Bugun: {n}", { n: boot.today })}</div></div>
      </div>
      <WarningStrip boot={boot} />
      {GROUPS.map((g) => {
        const list = g.sections.filter((s) => mine.includes(s));
        if (!list.length) return null;
        const Icon = ICON[g.key];
        return (
          <section key={g.key} className="mt-6">
            <h2 className="mb-2.5 flex items-center gap-2 text-sm font-semibold"><Icon className="size-4 text-primary" />{t(g.key)}<span className="text-xs font-normal text-muted-foreground">{t(FILE_OF[g.key])}</span></h2>
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              {list.map((s, i) => {
                const c = boot.counts[s];
                const p = c.total ? c.done / c.total : 0;
                return (
                  <motion.button key={s} type="button" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.04 }} onClick={() => go(s)}
                    className="group flex flex-col rounded-xl border bg-card p-5 text-left transition-all hover:border-primary/50 active:scale-[0.99]">
                    <div className="flex items-center justify-between gap-2"><span className="font-semibold">{SEC[s]}</span><span className="font-mono text-sm text-muted-foreground">{Math.floor(p * 100)}%</span></div>
                    <div className="mt-3 h-1.5 shrink-0 overflow-hidden rounded-full bg-muted"><motion.div initial={{ width: 0 }} animate={{ width: `${p * 100}%` }} className="h-full rounded-full bg-success" /></div>
                    <div className="mt-auto flex items-end justify-between gap-2 pt-3 text-xs text-muted-foreground">
                      <span>{fmtNum(c.done)} / {fmtNum(c.total)}{c.cards > c.total && <> · {t("{n} karta", { n: fmtNum(c.cards) })}</>}{c.need > 0 && <><br /><span className="text-warning">{t("Qo'lda ko'rish shart")}: {fmtNum(c.need)}</span></>}</span>
                      <span className="inline-flex items-center gap-1 font-medium text-primary">{t(!boot.me.edit.includes(s) ? "Ko'rish" : c.done ? "Davom ettirish" : "Boshlash")}<ChevronRight className="size-4 transition-transform group-hover:translate-x-0.5" /></span>
                    </div>
                  </motion.button>
                );
              })}
            </div>
          </section>
        );
      })}
    </div>
  );
}

function Inner() {
  const t = useT();
  const router = useRouter();
  const params = useSearchParams();
  const [menu, setMenu] = useState(false);
  const tab = params.get("b") ?? "";
  const openId = Number(params.get("id")) || null;
  const q = useQuery({ queryKey: ["nsi", "boot"], queryFn: nsi.boot, staleTime: 30_000 });
  useNsiLive(q.data?.me.id);
  const go = (b: string, id?: number) => {
    setMenu(false);
    router.push(`/nsi${b ? `?b=${b}${id ? `&id=${id}` : ""}` : ""}`, { scroll: false });
  };
  if (q.isError) return <div className="grid h-full place-items-center p-6"><ErrorState title={t("Yuklanmadi")} hint={errorMessage(q.error)} onRetry={() => void q.refetch()} retryLabel={t("Qayta urinish")} /></div>;
  if (!q.data) return <NsiSkeleton />;
  const boot = q.data;
  if (!boot.me.acked && boot.me.edit.length) return <AckGate boot={boot} />;
  const section = boot.me.sections.find((s) => s === tab);
  return (
    <div className="flex h-full">
      <aside className="hidden h-full w-64 shrink-0 border-r bg-sidebar md:block"><Nav boot={boot} tab={tab} go={go} /></aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center gap-3 border-b bg-background px-4 md:px-6 lg:px-8">
          <Sheet open={menu} onOpenChange={setMenu}>
            <SheetTrigger asChild><Button variant="ghost" size="icon" className="-ml-2 size-10 md:hidden" aria-label={t("Menyu")}><Menu className="size-5" /></Button></SheetTrigger>
            <SheetContent side="left" className="w-72 gap-0 bg-sidebar p-0"><SheetTitle className="sr-only">{t("Menyu")}</SheetTitle><Nav boot={boot} tab={tab} go={go} /></SheetContent>
          </Sheet>
          <span className="truncate text-sm font-semibold">{t("NSI tozalash")}</span>
          {section && <span className="hidden truncate text-sm text-muted-foreground sm:inline">/ {t(groupOfSection(section))} / {SEC[section]}</span>}
          <span className="ml-auto"><LiveDot /></span>
        </header>
        <Page className="min-h-0 flex-1">
          {section ? <WorkPage key={section} section={section} boot={boot} openId={openId} go={go} />
            : tab === "stats" ? <StatsView boot={boot} open={(s) => go(s)} /> : tab === "history" ? <HistoryView boot={boot} open={go} />
            : tab === "exchange" ? <ExchangeView boot={boot} /> : tab === "access" && boot.me.level === "manager" ? <AccessView />
            : tab && tab in SEC ? <EmptyState icon={KeyRound} title={t("Bo'lim yopiq")} hint={SEC[tab as Section]} /> : <Home boot={boot} go={go} />}
        </Page>
      </div>
    </div>
  );
}

export function NsiSkeleton() {
  return <div className="flex h-full"><div className="hidden w-64 border-r bg-sidebar p-4 md:block"><Skeleton className="h-9 w-40" /></div><div className="grid flex-1 content-start gap-4 p-6 sm:grid-cols-2"><Skeleton className="h-28" /><Skeleton className="h-28" /><Skeleton className="h-28" /></div></div>;
}

export function NsiRoot() {
  use(browser("JWT va til localStorage'da saqlanadi"));
  const router = useRouter();
  const ok = useAuth((s) => !!(s.access || s.refresh));
  useEffect(() => {
    if (!ok) router.replace("/login?next=/nsi");
  }, [ok, router]);
  return ok ? <Inner /> : <NsiSkeleton />;
}
