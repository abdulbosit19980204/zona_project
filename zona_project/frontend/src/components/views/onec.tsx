"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { CheckCircle2, CircleAlert, Database, Lock, PlugZap } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { toast } from "sonner";

import { Page, PageHeader } from "@/components/common/page";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { api, errorMessage } from "@/lib/api/client";

interface OneCConn {
  code: string; name: string; base_url: string; login: string; password_set: boolean; enabled: boolean; ready: boolean;
  checked_at: string | null; check_ok: boolean | null; check_ms: number | null; check_error: string;
  updated_at: string | null; updated_by: string;
}
interface OneCList { connections: OneCConn[]; allowed: string[]; blocked: string[] }
type CheckResult = OneCConn & { ok: boolean; ms: number; error: string };

const KEY = ["onec", "connections"];

/** 1C (DMS) ulanishi: FOOD va NONFOOD — manzil, login, parol (faqat yoziladi), yoqish, «Ulanishni tekshirish». */
export function OneCSettings() {
  const t = useTranslations("onec");
  const q = useQuery({ queryKey: KEY, queryFn: async () => (await api.get<OneCList>("onec/connections/")).data });
  return (
    <Page>
      <PageHeader title={t("title")} description={t("desc")} />
      <p className="mb-4 flex max-w-3xl items-start gap-2 rounded-lg bg-muted/50 p-3 text-xs text-muted-foreground">
        <Lock className="mt-0.5 size-3.5 shrink-0" />{t("help")}
      </p>
      {q.isLoading && <Skeleton className="h-64 w-full max-w-3xl" />}
      {q.error && <p className="text-sm text-destructive">{errorMessage(q.error)}</p>}
      {q.data && (
        <div className="grid max-w-5xl gap-4 lg:grid-cols-2">
          {q.data.connections.map((c) => <ConnCard key={c.code} conn={c} />)}
          <Card className="grid gap-3 p-5 text-sm lg:col-span-2">
            <div><span className="font-medium">{t("allowed")}:</span>{" "}
              {q.data.allowed.map((x) => <Badge key={x} variant="outline" className="mb-1 mr-1 font-mono font-normal">{x}</Badge>)}</div>
            <div><span className="font-medium">{t("blocked")}:</span>{" "}
              {q.data.blocked.map((x) => <Badge key={x} variant="destructive" className="mb-1 mr-1 font-mono font-normal">{x}</Badge>)}</div>
          </Card>
        </div>
      )}
    </Page>
  );
}

function ConnCard({ conn }: { conn: OneCConn }) {
  const t = useTranslations("onec");
  const qc = useQueryClient();
  const [f, setF] = useState({ base_url: conn.base_url, login: conn.login, password: "", enabled: conn.enabled });
  const save = useMutation({
    mutationFn: async () => (await api.patch<OneCConn>(`onec/connections/${conn.code}/`, {
      base_url: f.base_url, login: f.login, enabled: f.enabled, ...(f.password ? { password: f.password } : {}),
    })).data,
    onSuccess: async () => { setF((x) => ({ ...x, password: "" })); await qc.invalidateQueries({ queryKey: KEY }); toast.success(t("saved")); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const check = useMutation({
    mutationFn: async () => (await api.post<CheckResult>(`onec/connections/${conn.code}/check/`)).data,
    onSuccess: async (r) => {
      await qc.invalidateQueries({ queryKey: KEY });
      if (r.ok) toast.success(t("checkOk", { ms: r.ms }));
      else toast.error(t("checkFail", { error: r.error }));
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  return (
    <Card className="grid gap-4 p-5">
      <div className="flex items-center gap-2">
        <Database className="size-4 text-muted-foreground" />
        <h2 className="font-semibold">{conn.name || conn.code}</h2>
        <Badge variant={conn.ready ? "default" : "outline"} className="ml-auto font-normal">{conn.ready ? t("ready") : t("notReady")}</Badge>
      </div>
      <div className="grid gap-1.5"><Label>{t("url")}</Label>
        <Input value={f.base_url} onChange={(e) => setF({ ...f, base_url: e.target.value })} /></div>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="grid gap-1.5"><Label>{t("login")}</Label>
          <Input value={f.login} autoComplete="off" onChange={(e) => setF({ ...f, login: e.target.value })} /></div>
        <div className="grid gap-1.5"><Label>{t("password")}</Label>
          <Input type="password" autoComplete="new-password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} />
          <span className="text-xs text-muted-foreground">{conn.password_set ? t("passwordSet") : t("passwordEmpty")}</span></div>
      </div>
      <label className="flex items-center justify-between gap-4 text-sm">
        <span>{t("enabled")}</span>
        <Switch checked={f.enabled} onCheckedChange={(v) => setF({ ...f, enabled: v })} />
      </label>
      <div className="text-xs text-muted-foreground">
        {t("lastCheck")}:{" "}
        {conn.checked_at ? (
          <span className={conn.check_ok ? "text-emerald-600" : "text-destructive"}>
            {conn.check_ok ? <CheckCircle2 className="mr-1 inline size-3.5" /> : <CircleAlert className="mr-1 inline size-3.5" />}
            {format(new Date(conn.checked_at), "dd.MM HH:mm")}{conn.check_ms != null ? ` · ${conn.check_ms} ms` : ""}
            {conn.check_error ? ` · ${conn.check_error}` : ""}
          </span>
        ) : t("never")}
        {conn.updated_by && <span className="block">{t("by")}: {conn.updated_by}</span>}
      </div>
      <div className="flex flex-wrap gap-2">
        <Button onClick={() => save.mutate()} disabled={save.isPending}>{t("save")}</Button>
        <Button variant="outline" onClick={() => check.mutate()} disabled={check.isPending || !conn.password_set}>
          <PlugZap className="size-4" />{t("check")}
        </Button>
      </div>
    </Card>
  );
}
