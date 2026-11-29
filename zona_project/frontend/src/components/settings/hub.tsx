"use client";

import {
  BookA, Bot, Clock3, Database, History, Images, KeyRound, Link2, ListTodo, MessageSquareText, RefreshCcwDot, Settings2,
  Sparkles, UserCheck, UserRound, Users, Wrench, type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { Suspense } from "react";

import { Page, PageHeader } from "@/components/common/page";
import { SupportSettingsForm, SupportSettingsSection } from "@/components/support/settings";
import { Skeleton } from "@/components/ui/skeleton";
import { OneCPanel } from "@/components/views/onec";
import { PrbcConnSettings, PrbcHours } from "@/components/views/prbc";
import { PrbcAccess } from "@/components/views/prbc-access";
import { useCan } from "@/hooks/use-org";
import { cn } from "@/lib/utils";

import { AiTab } from "./ai-tab";
import { DictionaryTab } from "./dictionary-tab";
import { ProfileTab } from "./profile-tab";
import { UsersTab } from "./users-tab";

type Item = { key: string; icon: LucideIcon; admin?: boolean };
/** Bitta «Sozlamalar» markazi (U2): avval 5 joyda edi — /settings, /support/settings, /prbc/settings, /prbc/access, /onec.
 *  Eski manzillar shu yerga (mos bo'limga) yo'naltiriladi. Bo'lim — ?s=<kalit>. */
const GROUPS: { key: string; items: Item[] }[] = [
  {
    key: "gBot",
    items: [
      { key: "bots", icon: Bot, admin: true }, { key: "groups", icon: Users, admin: true },
      { key: "answering", icon: MessageSquareText, admin: true }, { key: "images", icon: Images, admin: true },
      { key: "history", icon: History, admin: true }, { key: "tasks", icon: ListTodo, admin: true },
      { key: "people", icon: Link2, admin: true }, { key: "general", icon: Settings2, admin: true },
    ],
  },
  {
    key: "gConn",
    items: [{ key: "ai", icon: Sparkles, admin: true }, { key: "prbc", icon: RefreshCcwDot, admin: true }, { key: "onec", icon: Database, admin: true }],
  },
  {
    key: "gRules",
    items: [{ key: "actions", icon: Wrench, admin: true }, { key: "owners", icon: UserCheck, admin: true }, { key: "hours", icon: Clock3, admin: true }],
  },
  {
    key: "gAccess",
    items: [{ key: "users", icon: KeyRound, admin: true }, { key: "profile", icon: UserRound }, { key: "dictionary", icon: BookA }],
  },
];
const SUPPORT_TABS = new Set(["bots", "groups", "answering", "images", "history", "tasks", "people", "general"]);

export function SettingsHub() {
  return <Suspense fallback={<Page><Skeleton className="h-96 rounded-xl" /></Page>}><HubInner /></Suspense>;
}

function HubInner() {
  const t = useTranslations("hub");
  const can = useCan();
  const params = useSearchParams();
  const groups = GROUPS.map((g) => ({ ...g, items: g.items.filter((i) => can.admin || !i.admin) })).filter((g) => g.items.length);
  const all = groups.flatMap((g) => g.items);
  const want = params.get("s") || params.get("tab");  // ?tab= — eski /settings?tab=profile havolalari
  const cur = all.find((i) => i.key === want) ?? all.find((i) => i.key === (can.admin ? "bots" : "profile")) ?? all[0];

  return (
    <Page>
      <PageHeader title={t("title")} description={t("description")} />
      <div className="grid gap-5 lg:grid-cols-[230px_1fr]">
        <nav aria-label={t("title")}
          className="-mx-1 flex gap-1 overflow-x-auto px-1 pb-1 lg:sticky lg:top-0 lg:mx-0 lg:flex-col lg:self-start lg:overflow-visible lg:px-0">
          {groups.map((g) => (
            <div key={g.key} className="flex shrink-0 gap-1 lg:mb-3 lg:flex-col">
              <div className="hidden px-3 pb-1 text-[11px] font-semibold uppercase tracking-[0.12em] text-muted-foreground lg:block">{t(g.key)}</div>
              {g.items.map((i) => {
                const on = i.key === cur.key;
                return (
                  <Link key={i.key} href={`/settings?s=${i.key}`} replace scroll={false} aria-current={on ? "page" : undefined}
                    className={cn("flex shrink-0 items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition-colors",
                      on ? "bg-primary/10 font-medium text-primary" : "text-muted-foreground hover:bg-muted hover:text-foreground")}>
                    <i.icon className="size-4 shrink-0" />{t(`s_${i.key}`)}
                  </Link>
                );
              })}
            </div>
          ))}
        </nav>
        <div className="min-w-0">
          <div className="mb-4 flex items-center gap-3">
            <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-primary/10 text-primary"><cur.icon className="size-4" /></span>
            <div className="min-w-0">
              <h2 className="font-semibold leading-tight">{t(`s_${cur.key}`)}</h2>
              <p className="text-xs text-muted-foreground">{t(`h_${cur.key}`)}</p>
            </div>
          </div>
          <Section k={cur.key} />
        </div>
      </div>
    </Page>
  );
}

function Section({ k }: { k: string }) {
  if (SUPPORT_TABS.has(k)) return <SupportSettingsSection tab={k} />;
  switch (k) {
    case "ai": return <div className="grid gap-6"><SupportSettingsForm part="ai" /><AiTab /></div>;
    case "prbc": return <PrbcConnSettings />;
    case "onec": return <OneCPanel />;
    case "actions": return <PrbcAccess section="actions" />;
    case "owners": return <SupportSettingsForm part="owners" />;
    case "hours": return <div className="grid gap-6"><SupportSettingsForm part="hours" /><PrbcHours /></div>;
    case "users": return <UsersTab />;
    case "dictionary": return <DictionaryTab />;
    default: return <ProfileTab />;
  }
}
