"use client";

import { useEffect, useState } from "react";

import { api } from "@/lib/api";

import type { LanguageChoice } from "./languageMenu";

// When some source was still answering, the check is asked again after each of these waits. The
// API keeps an unfinished answer from seconds to two minutes.
export const RECHECK_MS = [20_000, 60_000, 130_000];

const warmed = new Set<string>();

/**
 * The Language menu's choices for an episode, once `want` is set: null while the API is still
 * checking the sources. An answer that fails leaves the menu empty rather than retrying. One that
 * is only partial shows right away and is asked again a few times, so Portuguese subtitles found
 * a moment later join the menu.
 */
export function useLanguages(animeId: number, episode: number, want: boolean) {
  const [choices, setChoices] = useState<LanguageChoice[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [rechecks, setRechecks] = useState(0);

  useEffect(() => {
    if (!want || choices || failed) return;
    let cancelled = false;
    api
      .GET("/watch/languages/{anime_id}/{episode}", { params: { path: { anime_id: animeId, episode } } })
      .then(({ data }) => {
        if (cancelled) return;
        if (data) setChoices(data);
        else setFailed(true);
      })
      .catch(() => !cancelled && setFailed(true));
    return () => {
      cancelled = true;
    };
  }, [animeId, episode, want, choices, failed]);

  const partial = choices?.some((c) => c.partial) ?? false;
  useEffect(() => {
    if (!want || !partial || rechecks >= RECHECK_MS.length) return;
    let cancelled = false;
    const id = setTimeout(() => {
      api
        .GET("/watch/languages/{anime_id}/{episode}", { params: { path: { anime_id: animeId, episode } } })
        .then(({ data }) => !cancelled && data && setChoices(data))
        // The answer already shown stays.
        .catch(() => undefined)
        .finally(() => !cancelled && setRechecks((n) => n + 1));
    }, RECHECK_MS[rechecks]);
    return () => {
      cancelled = true;
      clearTimeout(id);
    };
  }, [animeId, episode, want, partial, rechecks]);

  return { choices, failed };
}

/** Has the API check an episode's languages ahead of time (the next one), once per visit. */
export function warmLanguages(animeId: number, episode: number) {
  const key = `${animeId}/${episode}`;
  if (warmed.has(key)) return;
  warmed.add(key);
  void api
    .GET("/watch/languages/{anime_id}/{episode}", { params: { path: { anime_id: animeId, episode } } })
    .catch(() => undefined);
}
