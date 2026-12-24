"use client";

import { errorCode } from "@app/api-client";
import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/Button";
import { Field } from "@/components/ui/Field";
import { useToast } from "@/components/ui/Toast";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api";

/** The address used to reset the password by email. It only counts once it is confirmed. */
export function EmailPanel({ email, confirmed }: { email: string | null; confirmed: boolean }) {
  const t = useTranslations("account.email");
  const tErr = useTranslations("errors");
  const toast = useToast();
  const router = useRouter();
  const [editing, setEditing] = useState(false);
  const [value, setValue] = useState("");
  const [password, setPassword] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  function fail(error: unknown) {
    const code = errorCode(error);
    setProblem(tErr.has(code) ? tErr(code) : tErr("unknown"));
  }

  async function save(e: FormEvent) {
    e.preventDefault();
    setProblem(null);
    setBusy(true);
    try {
      const { response, error } = await api.PUT("/me/email", { body: { email: value, password } });
      if (!response.ok) return fail(error);
      setEditing(false);
      setValue("");
      setPassword("");
      toast(t("sent"), "success");
      router.refresh();
    } catch {
      setProblem(tErr("network"));
    } finally {
      setBusy(false);
    }
  }

  async function resend() {
    setBusy(true);
    try {
      const { response, error } = await api.POST("/me/email/resend");
      if (response.ok) toast(t("sent"), "success");
      else toast(tErr.has(errorCode(error)) ? tErr(errorCode(error)) : tErr("unknown"), "error");
    } catch {
      toast(tErr("network"), "error");
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    try {
      const { response } = await api.DELETE("/me/email");
      if (response.ok) {
        toast(t("removed"));
        router.refresh();
      } else toast(tErr("unknown"), "error");
    } catch {
      toast(tErr("network"), "error");
    } finally {
      setBusy(false);
    }
  }

  if (editing) {
    return (
      <form onSubmit={save} className="flex max-w-sm flex-col gap-4">
        <Field label={t("address")} type="email" autoComplete="email" inputMode="email" maxLength={254} value={value} onChange={(e) => setValue(e.target.value)} required autoFocus />
        <Field label={t("password")} type="password" autoComplete="current-password" hint={t("passwordHint")} value={password} onChange={(e) => setPassword(e.target.value)} required />
        {problem && (
          <p role="alert" className="text-sm text-danger">
            {problem}
          </p>
        )}
        <div className="flex flex-wrap gap-3">
          <Button type="submit" disabled={busy}>
            {busy ? t("sending") : t("send")}
          </Button>
          <Button variant="ghost" onClick={() => setEditing(false)}>
            {t("cancel")}
          </Button>
        </div>
      </form>
    );
  }

  if (!email) {
    return (
      <div className="flex flex-col gap-4">
        <p className="text-sm text-muted">{t("none")}</p>
        <Button className="self-start" onClick={() => setEditing(true)}>
          {t("add")}
        </Button>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <b className="break-all text-lg">{email}</b>
        <span className={`rounded-full border border-line-strong px-2.5 py-0.5 text-xs ${confirmed ? "text-success" : "text-soft"}`}>
          {confirmed ? `✓ ${t("confirmed")}` : t("pending")}
        </span>
      </div>
      <p className="text-sm text-muted">{confirmed ? t("confirmedBody") : t("pendingBody", { email })}</p>
      <div className="flex flex-wrap gap-3">
        {confirmed ? null : (
          <Button variant="secondary" onClick={resend} disabled={busy}>
            {t("resend")}
          </Button>
        )}
        <Button variant={confirmed ? "secondary" : "ghost"} onClick={() => setEditing(true)}>
          {t("change")}
        </Button>
        <Button variant="ghost" onClick={remove} disabled={busy}>
          {t("remove")}
        </Button>
      </div>
    </div>
  );
}
