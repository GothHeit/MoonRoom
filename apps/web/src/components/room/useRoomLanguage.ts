"use client";

import { useEffect, useRef } from "react";

import { instantMove, startWith, type LanguageChoice, type NowPlaying } from "@/components/player/languageMenu";
import { sameStream } from "@/components/player/streams";
import type { StreamChoice } from "@/lib/watch-target";

import type { RoomBinding } from "./useRoomSync";

type Args = {
  room: RoomBinding | undefined;
  /** The stream the room asked for. */
  asked: StreamChoice;
  /** The stream is up and its tracks are known. */
  loaded: boolean;
  now: NowPlaying;
  /** The Language menu's choices; null while they are being checked. */
  choices: LanguageChoice[] | null;
  /** The check failed, so there is nothing to look in. */
  failed: boolean;
  chooseAudio: (id: number) => void;
  /** Shows a subtitle track without saving it as the viewer's choice. */
  showSubtitle: (index: number) => void;
  /** The subtitles later streams start on, without saving them. */
  startOn: (subs: string) => void;
  /** Asks for the stream again, on the room's language. */
  retry: () => void;
};

/**
 * Keeps this player on the language the host picked for the room. A pick the loaded stream carries
 * only changes tracks; one it doesn't asks for the stream again. (A pick that moves the room to
 * another stream reloads the player, which then starts on the language by itself.) Nothing is
 * saved as the viewer's own preference.
 *
 * Also says whether the stream lost the language (another episode, a source that failed), and
 * which stream has it: undefined while that is being checked, null when none does.
 */
export function useRoomLanguage(o: Args): { lost: boolean; better: StreamChoice | null | undefined; unavailable: boolean } {
  const wanted = o.room?.language ?? null;
  const version = wanted?.version;
  const move = wanted && o.loaded ? instantMove({ ...wanted, ...o.asked }, o.now) : null;

  const followed = useRef(version);
  useEffect(() => {
    if (!wanted || !o.loaded || followed.current === wanted.version) return;
    followed.current = wanted.version;
    o.startOn(startWith(wanted).subs);
    if (!move) {
      o.retry();
      return;
    }
    if (move.audio !== undefined && move.audio !== o.now.audioTrack) o.chooseAudio(move.audio);
    o.showSubtitle(move.subtitle);
    // Once per pick, on the tracks loaded at that moment.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [version, o.loaded]);

  if (!wanted) return { lost: false, better: null, unavailable: false };
  const lost = o.loaded && move === null;
  if (o.choices === null) return { lost, better: o.failed ? null : undefined, unavailable: false };
  const found = o.choices.find((c) => c.language === wanted.language && c.kind === wanted.kind);
  if (!found || found.state === "none" || !found.source || !found.lang) {
    return { lost, better: null, unavailable: lost && found !== undefined && !found.partial };
  }
  const better: StreamChoice = { source: found.source, lang: found.lang };
  // The stream the check names is the one playing: its language just doesn't show in the tracks.
  if (sameStream(better, o.now)) return { lost: false, better: null, unavailable: false };
  return { lost, better, unavailable: false };
}
