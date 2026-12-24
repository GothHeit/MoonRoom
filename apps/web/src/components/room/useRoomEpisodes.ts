"use client";

import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import { roomListing } from "@/lib/room-listing";

import type { RoomState } from "./useRoom";

type Listed = { episodes: number[]; thumbnails: Record<string, string> };

/** The room's episodes, asked for again when the host moves it to a stream that may list others.
 * The list already shown stays until the new one is in, and when it can't be had. */
export function useRoomEpisodes(room: RoomState, initial: Listed): Listed {
  const { source, lang } = roomListing(room);
  const key = `${source}-${lang}`;
  const [listed, setListed] = useState({ key, ...initial });
  const current = listed.key === key;

  useEffect(() => {
    if (current) return;
    let cancelled = false;
    api
      .GET("/watch/{source}/{anime_id}/episodes", { params: { path: { source, anime_id: room.anime_id }, query: { lang } } })
      .then(({ data }) => {
        if (cancelled || !data) return;
        setListed({ key, episodes: [...data.episodes].sort((a, b) => a - b), thumbnails: data.thumbnails ?? {} });
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [current, key, source, lang, room.anime_id]);

  return listed;
}
