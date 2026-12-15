"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { LockKeyhole } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { use, useCallback, useEffect, useState } from "react";
import { browser } from "react-dom";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { PrbcPasswordForm, PrbcTelegram } from "@/components/auth/prbc-login";
import { Brand } from "@/components/layout/sidebar";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { I18nProvider } from "@/i18n/provider";
import { errorMessage } from "@/lib/api/client";
import { authApi } from "@/lib/api/endpoints";
import type { PrbcLoginResult } from "@/lib/api/types";
import { useAuth } from "@/stores/auth";

const schema = z.object({
  username: z.string().trim().min(1),
  password: z.string().min(1),
});
type Values = z.infer<typeof schema>;

/** Kirgandan keyin: faqat inventarizatsiya logini — o'z moduliga; ?next= bo'lsa — o'sha sahifaga. */
function home(role?: string) {
  if (role === "nsi") return "/nsi";
  if (role === "aiusage") return "/my-ai";
  if (role === "inventory") return "/inventory";
  const next = typeof window !== "undefined" ? new URLSearchParams(window.location.search).get("next") : null;
  return next && next.startsWith("/") && !next.startsWith("//") ? next : "/";
}

function LoginForm() {
  const t = useTranslations("login");
  const router = useRouter();
  const setSession = useAuth((s) => s.setSession);
  const access = useAuth((s) => s.access);
  const role = useAuth((s) => s.user?.role);
  const [error, setError] = useState("");
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { username: "", password: "" } });
  // PRBC orqali kirish yoqilganmi (o'chiq yoki backend javob bermasa — faqat panel logini)
  const [prbc, setPrbc] = useState<boolean | null>(null);

  useEffect(() => {
    if (access) router.replace(home(role));
  }, [access, role, router]);

  useEffect(() => {
    authApi.prbcInfo().then((r) => setPrbc(r.enabled), () => setPrbc(false));
  }, []);

  const finish = useCallback((r: PrbcLoginResult) => {
    if (!r.access || !r.refresh || !r.user) return;
    setSession({ access: r.access, refresh: r.refresh }, r.user);
    router.replace(home(r.user.role));
  }, [router, setSession]);

  const onSubmit = form.handleSubmit(async ({ username, password }) => {
    setError("");
    try {
      const r = await authApi.login(username, password);
      setSession(r, r.user);
      router.replace(home(r.user.role));
    } catch (e) {
      setError(errorMessage(e));
    }
  });

  const panelForm = (
    <form onSubmit={onSubmit} noValidate>
      <FieldGroup>
        <Field data-invalid={!!form.formState.errors.username}>
          <FieldLabel htmlFor="username">{t("username")}</FieldLabel>
          <Input id="username" autoComplete="username" autoFocus {...form.register("username")} />
        </Field>
        <Field data-invalid={!!form.formState.errors.password}>
          <FieldLabel htmlFor="password">{t("password")}</FieldLabel>
          <Input id="password" type="password" autoComplete="current-password" {...form.register("password")} />
        </Field>
        {error && <FieldError>{error}</FieldError>}
        <Button type="submit" size="lg" disabled={form.formState.isSubmitting}>
          <LockKeyhole className="size-4" />{form.formState.isSubmitting ? t("submitting") : t("submit")}
        </Button>
      </FieldGroup>
    </form>
  );

  return (
    <div className="canvas-grid grid h-full place-items-center overflow-y-auto p-6">
      <Card className="glass w-full max-w-md gap-6 p-8 shadow-2xl">
        <Brand />
        <div>
          <h1 className="text-xl font-semibold">{t("title")}</h1>
          <p className="mt-1 text-sm text-muted-foreground">{t("subtitle")}</p>
        </div>
        {prbc === null ? null : prbc ? (
          <Tabs defaultValue="prbc" className="gap-4">
            <TabsList className="w-full">
              <TabsTrigger value="prbc">{t("tabPrbc")}</TabsTrigger>
              <TabsTrigger value="telegram">{t("tabTelegram")}</TabsTrigger>
              <TabsTrigger value="panel">{t("tabPanel")}</TabsTrigger>
            </TabsList>
            <TabsContent value="prbc"><PrbcPasswordForm onDone={finish} /></TabsContent>
            <TabsContent value="telegram"><PrbcTelegram onDone={finish} /></TabsContent>
            <TabsContent value="panel">{panelForm}</TabsContent>
          </Tabs>
        ) : panelForm}
        <p className="text-xs text-muted-foreground">{t(prbc ? "hintPrbc" : "hint")}</p>
        <p className="-mt-3 text-xs text-muted-foreground">Claude sarfini kuzatish uchun: <Link href="/register" className="text-primary underline-offset-4 hover:underline">ro&apos;yxatdan o&apos;tish</Link></p>
      </Card>
    </div>
  );
}

export function LoginScreen() {
  use(browser("Kirish holati localStorage'da"));
  return (
    <I18nProvider>
      <LoginForm />
    </I18nProvider>
  );
}
