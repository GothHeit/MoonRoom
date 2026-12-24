"use client";

import type { components } from "@app/api-client";
import { useCallback, useEffect, useRef, type RefObject } from "react";

import { drain } from "@/lib/drain";

type Report = components["schemas"]["TvPlaybackIn"];

export const REPORT_INTERVAL_MS = 30_000;
const MAX_ERROR_KINDS = 12;

function secondsAhead(v: HTMLVideoElement): number {
  for (let i = 0; i < v.buffered.length; i++) {
    if (v.buffered.start(i) <= v.currentTime + 0.5 && v.buffered.end(i) >= v.currentTime) return v.buffered.end(i) - v.currentTime;
  }
  return 0;
}

function send(body: Report) {
  return fetch("/api/proxy/tv/playback", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    keepalive: true,
  })
    .then(drain)
    .catch(() => undefined);
}

/**
 * While a library title plays (`animeId` is null for anything else), tells the API every 30 s how
 * the connection is keeping up: buffer, bandwidth, which copy is on and how often playback ran
 * dry. It only goes to the server's log. Returns the function that counts a player error.
 */
export function usePlaybackReports(
  video: RefObject<HTMLVideoElement | null>,
  animeId: number | null,
  rates: () => { copy: number; bandwidth: number },
) {
  const errors = useRef<Record<string, number>>({});

  useEffect(() => {
    const v = video.current;
    if (!v || animeId === null) return;
    errors.current = {};
    let stalls = 0;
    let stalled = 0;
    let since: number | null = null;
    let begun = false;
    let moved = false;
    const settle = () => {
      if (since === null) return;
      stalled += performance.now() - since;
      since = null;
    };
    const onPlaying = () => {
      begun = true;
      moved = false;
      settle();
    };
    // Loading at the start or after a jump is expected; running dry in between is a stall.
    const onSeeking = () => {
      moved = true;
      settle();
    };
    const onWaiting = () => {
      if (!begun || moved || v.seeking || since !== null) return;
      stalls += 1;
      since = performance.now();
    };
    const timer = setInterval(() => {
      if (v.paused && stalls === 0) return;
      const open = since !== null;
      settle();
      if (open) since = performance.now();
      const { copy, bandwidth } = rates();
      void send({
        anime_id: animeId,
        position_s: v.currentTime || 0,
        ahead_s: secondsAhead(v),
        copy_mbps: copy / 1e6,
        bandwidth_mbps: bandwidth / 1e6,
        stalls,
        stalled_s: stalled / 1000,
        dropped_frames: v.getVideoPlaybackQuality?.().droppedVideoFrames ?? 0,
        errors: errors.current,
      });
      stalls = 0;
      stalled = 0;
      errors.current = {};
    }, REPORT_INTERVAL_MS);
    v.addEventListener("playing", onPlaying);
    v.addEventListener("seeking", onSeeking);
    v.addEventListener("waiting", onWaiting);
    return () => {
      clearInterval(timer);
      v.removeEventListener("playing", onPlaying);
      v.removeEventListener("seeking", onSeeking);
      v.removeEventListener("waiting", onWaiting);
    };
  }, [video, animeId, rates]);

  return useCallback((details: string) => {
    const name = details.replace(/\W/g, "").slice(0, 40) || "unknown";
    const counts = errors.current;
    if (name in counts || Object.keys(counts).length < MAX_ERROR_KINDS) counts[name] = (counts[name] ?? 0) + 1;
  }, []);
}
