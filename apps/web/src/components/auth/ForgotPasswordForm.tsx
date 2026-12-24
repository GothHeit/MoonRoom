"use client";

import { errorCode } from "@app/api-client";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { Field } from "@/components/ui/Field";

/** Asks for the account's email. The answer is the same whether or not the address is known. */
export function ForgotPasswordForm() {
  const t = useTranslations("forgotPassword");
  const tErr = useTranslations("errors");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const email = String(new FormData(e.currentTarget).get("email") ?? "");
    setPending(true);
    setError(null);
    try {
      const res = await fetch("/api/auth/forgot-password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      });
      if (res.ok) {
        setSent(true);
        return;
      }
      const code = errorCode(await res.json().catch(() => undefined));
      setError(tErr.has(code) ? tErr(code) : tErr("unknown"));
    } catch {
      setError(tErr("network"));
    } finally {
      setPending(false);
    }
  }

  if (sent) {
    return (
      <div className="flex flex-col gap-4">
        <h2 className="text-lg font-bold">{t("sentTitle")}</h2>
        <p className="text-muted">{t("sentBody")}</p>
        <Button variant="secondary" onClick={() => setSent(false)}>
          {t("again")}
        </Button>
      </div>
    );
  }

  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-4 short:gap-2">
      <p className="text-sm text-muted">{t("intro")}</p>
      <Field label={t("email")} name="email" type="email" required autoFocus autoComplete="email" inputMode="email" maxLength={254} />
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      <Button type="submit" disabled={pending}>
        {pending ? t("sending") : t("submit")}
      </Button>
      <p className="text-sm text-muted">{t("noEmail")}</p>
    </form>
  );
}
