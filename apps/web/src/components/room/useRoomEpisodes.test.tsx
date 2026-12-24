import { renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const get = vi.fn();
vi.mock("@/lib/api", () => ({ api: { GET: get } }));

const { useRoomEpisodes } = await import("./useRoomEpisodes");
type Room = Parameters<typeof useRoomEpisodes>[0];

const room = { source: "zoko", lang: "sub", anime_id: 4, episode: 1, language: null } as Room;
const initial = { episodes: [1, 2], thumbnails: {} };

beforeEach(() => {
  get.mockReset().mockResolvedValue({ data: { episodes: [3, 1, 2] } });
});

describe("useRoomEpisodes", () => {
  it("lists the episodes of the stream the room moved to", async () => {
    const { result, rerender } = renderHook((r: Room) => useRoomEpisodes(r, initial), { initialProps: room });
    rerender({ ...room, episode: 2 });
    expect(get).not.toHaveBeenCalled();
    rerender({ ...room, source: "kaa", lang: "dub" });
    expect(result.current.episodes).toEqual([1, 2]);
    await waitFor(() => expect(result.current.episodes).toEqual([1, 2, 3]));
    expect(get).toHaveBeenCalledExactlyOnceWith("/watch/{source}/{anime_id}/episodes", {
      params: { path: { source: "kaa", anime_id: 4 }, query: { lang: "dub" } },
    });
  });

  it("asks every source once a language is picked, and keeps the old list when that fails", async () => {
    get.mockRejectedValue(new Error("offline"));
    const { result, rerender } = renderHook((r: Room) => useRoomEpisodes(r, initial), { initialProps: room });
    rerender({ ...room, language: { language: "pt", kind: "sub", version: 2 } });
    await waitFor(() => expect(get).toHaveBeenCalledWith(expect.anything(), { params: { path: { source: "auto", anime_id: 4 }, query: { lang: "sub" } } }));
    expect(result.current.episodes).toEqual([1, 2]);
  });
});
