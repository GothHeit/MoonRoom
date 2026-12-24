"use client";

import { useEffect, useRef } from "react";

import { sameStream } from "@/components/player/streams";
import type { StreamChoice } from "@/lib/watch-target";

import type { RoomBinding } from "./useRoomSync";

/** At most this many moves per episode, so two flaky sources can never bounce the room. */
const MAX_FOLLOWS = 3;
const follows = new Map<string, number>();
/** Streams that couldn't play an episode here, so looking for the room's language skips them. */
const broken = new Set<string>();
/** How long the player that the room reloads still tells the host why it moved. */
const TELL_MS = 15_000;
/** `why`: the stream couldn't play, or it played without the language the host picked. */
type Move = { why: "failed" | "language"; from: StreamChoice; to: StreamChoice };
let lastMove: (Move & { key: string; at: number }) | null = null;

const streamKey = (key: string, s: StreamChoice) => `${key}-${s.source}-${s.lang}`;

/** The room's latest move away from a stream that wouldn't do for this episode, if it just happened. */
export function recentFollow(animeId: number, episode: number): Move | null {
  const move = lastMove;
  if (!move || move.key !== `${animeId}-${episode}` || Date.now() - move.at > TELL_MS) return null;
  return { why: move.why, from: move.from, to: move.to };
}

type Args = {
  room: RoomBinding | undefined;
  animeId: number;
  episode: number;
  /** The stream the room asked for. */
  asked: StreamChoice;
  /** The stream that answered: another one when the asked one couldn't play. */
  playing: StreamChoice;
  /** The stream has answered (the player has a URL). */
  ready: boolean;
  /** Nothing could play what the room asked for. */
  failed?: boolean;
  /** The room lets the API choose, so any stream that answers is the room's. */
  automatic: boolean;
  /** Whether the stream lost the room's language, and the stream that has it (see useRoomLanguage). */
  language?: { lost: boolean; better: StreamChoice | null | undefined };
};

/**
 * When the room's stream can't play for the host and another one answered, moves the room to
 * the one that plays, so the host's pick never looks ignored and everyone ends up on the same
 * stream. When the host picked a language, the stream that has it comes first, also when the
 * room's own stream plays but lacks it on this episode. Returns true while the room is being
 * moved, so the player can skip the "other source" notice for the host.
 */
export function useFollowFallback({ room, animeId, episode, asked, playing, ready, failed = false, automatic, language }: Args): boolean {
  const key = `${animeId}-${episode}`;
  const fellBack = ready && !automatic && !sameStream(asked, playing);
  const wanted = room?.language ?? null;
  const better = language?.better;
  // The stream with the language is still being looked for: that decides where to go.
  const looking = wanted !== null && better === undefined && (fellBack || failed || language?.lost === true);
  const moves = room?.switchStream !== undefined && (fellBack || failed || language?.lost === true) && (follows.get(key) ?? 0) < MAX_FOLLOWS;

  const usable = (s: StreamChoice | null | undefined): s is StreamChoice => !!s && !sameStream(s, asked) && !broken.has(streamKey(key, s));
  const target = !moves || looking ? null : wanted && usable(better) ? better : fellBack ? playing : null;
  const done = useRef(false);

  useEffect(() => {
    if (!target || done.current || !room?.switchStream) return;
    done.current = true;
    follows.set(key, (follows.get(key) ?? 0) + 1);
    if (fellBack || failed) broken.add(streamKey(key, asked));
    lastMove = { key, why: fellBack || failed ? "failed" : "language", from: asked, to: target, at: Date.now() };
    void room.switchStream(target, wanted ?? undefined);
    // Runs once per player: the room reloads it on the new stream.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [target !== null]);

  return target !== null || (moves && looking);
}
