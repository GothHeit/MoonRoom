"use client";

import { useTranslations } from "next-intl";

import { Faces } from "@/components/comments/CommentsPanel";
import type { PartSummary } from "@/components/comments/usePartSummary";

import { Link } from "@/i18n/navigation";

import { setAutoNext } from "./autoNext";

type Props = {
  /** The next episode, or undefined at the end of the season. */
  next: number | undefined;
  film?: boolean;
  /** Seconds left before the next episode starts, or null when no countdown runs. */
  countdown: number | null;
  autoNext: boolean;
  backHref: string;
  onPlayNext: () => void;
  onCancelCountdown: () => void;
  /** Upright on a phone, the picture is a short strip (a room with its chat open): one row,
   * between the title and the seek bar. */
  strip?: boolean;
  /** Friends' comments on the episode that just ended, with a way to open them. */
  comments?: { summary: PartSummary; part: string; onOpen: () => void } | null;
};

/** One quiet line under the card's buttons: who commented, and Read. */
function CommentsLine({ summary, part, onOpen }: NonNullable<Props["comments"]>) {
  const t = useTranslations("comments");
  return (
    <button
      type="button"
      onClick={onOpen}
      className="press mt-4 flex min-h-11 w-full items-center gap-3 border-t border-line pt-3 text-left"
    >
      <Faces people={summary.people} size={24} />
      <span className="min-w-0 flex-1 text-sm text-soft">{t("friendLine", { count: summary.total, part })}</span>
      <span className="text-sm font-bold text-accent">{t("read")}</span>
    </button>
  );
}

/** Shown when an episode ends: the next episode with its countdown, or a way back. */
export function EndCard({ next, film, countdown, autoNext, backHref, onPlayNext, onCancelCountdown, strip, comments }: Props) {
  const t = useTranslations("player");
  const row = strip
    ? "max-sm:portrait:bottom-22 max-sm:portrait:flex max-sm:portrait:items-center max-sm:portrait:justify-between max-sm:portrait:gap-3 max-sm:portrait:py-1 max-sm:portrait:pl-4 max-sm:portrait:pr-1.5 max-[359px]:portrait:gap-2 max-[359px]:portrait:pl-3"
    : "";
  const text = strip ? "max-sm:portrait:min-w-0 max-sm:portrait:text-sm max-sm:portrait:leading-tight max-[359px]:portrait:text-xs" : "";
  const actions = strip ? "max-sm:portrait:mt-0 max-sm:portrait:shrink-0 max-sm:portrait:px-3.5 max-[359px]:portrait:px-2.5 max-[359px]:portrait:text-xs" : "";
  return (
    <div className={`pop-in absolute bottom-28 right-4 w-[min(22rem,calc(100%-2rem))] origin-bottom-right rounded-ui border border-line bg-surface p-4 shadow-lg sm:right-8 ${row}`}>
      {next !== undefined ? (
        <>
          <p className={`font-medium ${text}`} aria-live="polite">
            {countdown === null ? (
              t("nextReady", { episode: next })
            ) : (
              <>
                <span className={strip ? "max-sm:portrait:hidden" : ""}>{t("nextIn", { episode: next, seconds: countdown })}</span>
                {strip && <span className="hidden max-sm:portrait:inline">{t("nextInShort", { episode: next, seconds: countdown })}</span>}
              </>
            )}
          </p>
          <div className={`mt-4 flex flex-wrap gap-2 ${strip ? "max-sm:portrait:mt-0 max-sm:portrait:shrink-0 max-sm:portrait:gap-1.5" : ""}`}>
            <button type="button" onClick={onPlayNext} className={`press inline-flex min-h-11 items-center justify-center rounded-full bg-accent px-5 py-2 text-sm font-bold text-on-accent ${actions}`}>
              {t("playNow")}
            </button>
            {countdown !== null && (
              <button
                type="button"
                onClick={onCancelCountdown}
                className={`press inline-flex min-h-11 items-center justify-center rounded-full border border-line-strong px-5 py-2 text-sm font-bold ${actions}`}
              >
                {t("cancel")}
              </button>
            )}
          </div>
          <label className={`mt-4 flex items-center gap-2 text-sm text-muted ${strip ? "max-sm:portrait:hidden" : ""}`}>
            <input
              type="checkbox"
              checked={autoNext}
              onChange={(e) => {
                setAutoNext(e.target.checked);
                if (!e.target.checked) onCancelCountdown();
              }}
              className="accent-accent"
            />
            {t("autoNext")}
          </label>
        </>
      ) : (
        <>
          <p className={`font-medium ${text}`}>{t(film ? "finishedFilm" : "finished")}</p>
          <Link href={backHref} className={`mt-4 press inline-flex min-h-11 items-center justify-center rounded-full bg-accent px-5 py-2 text-sm font-bold text-on-accent ${actions}`}>
            {t("back")}
          </Link>
        </>
      )}
      {comments && comments.summary.total > 0 && <CommentsLine {...comments} />}
    </div>
  );
}
