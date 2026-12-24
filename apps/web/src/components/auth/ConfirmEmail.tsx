"use client";

import { errorCode } from "@app/api-client";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

type State = "checking" | "done" | "taken" | "dead";

/** Confirms the address with the token in the #fragment as soon as the page opens. */
export function ConfirmEmail() {
  const t = useTranslations("confirmEmail");
  const [state, setState] = useState<State>("checking");

  useEffect(() => {
    let cancelled = false;
    async function confirm() {
      const token = decodeURIComponent(window.location.hash.slice(1));
      let next: State = "dead";
      if (token) {
        try {
          const res = await fetch("/api/auth/email/confirm", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ token }),
          });
          if (res.ok) next = "done";
          else if (errorCode(await res.json().catch(() => undefined)) === "email_taken") next = "taken";
        } catch {
          // Shown as a dead link; opening it again retries.
        }
      }
      if (cancelled) return;
      // The token is spent either way: keep it out of the address bar and history.
      window.history.replaceState(null, "", window.location.pathname);
      setState(next);
    }
    void confirm();
    return () => {
      cancelled = true;
    };
  }, []);

  if (state === "checking") return <p className="text-muted">{t("checking")}</p>;
  return (
    <div className="flex flex-col gap-2">
      <h2 className="text-lg font-bold">{t(`${state}Title`)}</h2>
      <p className="text-muted">{t(`${state}Body`)}</p>
    </div>
  );
}
