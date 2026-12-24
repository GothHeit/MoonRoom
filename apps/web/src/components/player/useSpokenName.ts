import { useTranslations } from "next-intl";
import { useCallback } from "react";

import type { LanguageChoice } from "./languageMenu";

/** Names a choice of the Language menu, e.g. "Portuguese · Dubbed". */
export function useSpokenName() {
  const t = useTranslations("player");
  return useCallback(
    ({ language, kind }: Pick<LanguageChoice, "language" | "kind">) =>
      t("language.name", { language: t(`language.${language}`), kind: t(`language.${kind}`) }),
    [t],
  );
}
