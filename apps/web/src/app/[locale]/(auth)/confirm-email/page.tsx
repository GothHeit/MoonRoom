import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { AuthCard } from "@/components/auth/AuthCard";
import { ConfirmEmail } from "@/components/auth/ConfirmEmail";
import { Link } from "@/i18n/navigation";
import { titled } from "@/lib/page-title";

export async function generateMetadata({ params }: PageProps<"/[locale]/confirm-email">): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "confirmEmail" });
  return { ...titled(t("title")), robots: { index: false, follow: false } };
}

export default async function ConfirmEmailPage({ params }: PageProps<"/[locale]/confirm-email">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("confirmEmail");

  return (
    <AuthCard
      title={t("title")}
      footer={
        <Link href="/" className="font-bold text-accent hover:underline">
          {t("home")}
        </Link>
      }
    >
      {/* The token is after the #, which the browser never sends anywhere. */}
      <ConfirmEmail />
    </AuthCard>
  );
}
