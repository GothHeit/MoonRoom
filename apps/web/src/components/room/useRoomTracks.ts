"use client";

import { useCallback, useState } from "react";

import { baseLang, startWith } from "@/components/player/languageMenu";
import type { StartTracks } from "@/lib/watch-target";

import type { RoomState } from "./useRoom";

/**
 * The audio and subtitles this viewer's player starts on: the language the host picked for the
 * room, else the viewer's saved choice. Tracks the viewer picks for themselves win over both, on
 * the next episodes too, until the host picks a language again.
 */
export function useRoomTracks(language: RoomState["language"], savedSubtitles: string | null) {
  const version = language?.version ?? 0;
  const [own, setOwn] = useState<(StartTracks & { version: number }) | null>(null);
  const mine = own?.version === version ? own : null;
  const picked = language ? startWith(language) : null;

  const keepOwn = useCallback(
    (tracks: StartTracks) => setOwn((now) => ({ ...(now?.version === version ? now : null), ...tracks, version })),
    [version],
  );
  const forgetOwn = useCallback(() => setOwn(null), []);

  return {
    audio: mine?.audio ?? picked?.audio,
    subtitleLang: mine?.subs ?? picked?.subs ?? savedSubtitles,
    keepOwn,
    forgetOwn,
  };
}

/** How the API is asked for the audio a track speaks ("original" for Japanese), or undefined
 * when its tag names no language. */
export function audioToKeep(tag: string | undefined): string | undefined {
  const code = baseLang(tag);
  if (code === "ja") return "original";
  return /^[a-z]{2,3}$/.test(code) && code !== "und" ? code : undefined;
}
