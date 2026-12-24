import { renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { recentFollow, useFollowFallback } from "./useFollowFallback";
import type { RoomBinding } from "./useRoomSync";

const asked = { source: "animesdigital", lang: "sub" as const };
const zoko = { source: "zoko", lang: "sub" as const };

function room(switchStream?: RoomBinding["switchStream"], language: RoomBinding["language"] = null) {
  return { switchStream, language } as RoomBinding;
}

describe("useFollowFallback", () => {
  it("moves the room to the stream that played when the host's pick fell back", () => {
    const switchStream = vi.fn();
    const { result } = renderHook(() =>
      useFollowFallback({ room: room(switchStream), animeId: 1, episode: 1, asked, playing: zoko, ready: true, automatic: false }),
    );
    expect(result.current).toBe(true);
    expect(switchStream).toHaveBeenCalledWith(zoko, undefined);
    // The player the room reloads tells the host why.
    expect(recentFollow(1, 1)).toEqual({ why: "failed", from: asked, to: zoko });
    expect(recentFollow(1, 2)).toBeNull();
  });

  it("leaves the room alone for guests, when the asked stream played, and while loading", () => {
    const switchStream = vi.fn();
    const cases = [
      { room: room(undefined), playing: zoko, ready: true },
      { room: room(switchStream), playing: asked, ready: true },
      { room: room(switchStream), playing: zoko, ready: false },
    ];
    for (const c of cases) {
      const { result } = renderHook(() => useFollowFallback({ ...c, animeId: 2, episode: 1, asked, automatic: false }));
      expect(result.current).toBe(false);
    }
    expect(switchStream).not.toHaveBeenCalled();
  });

  it("stops after a few moves on one episode, so flaky sources can't bounce the room", () => {
    const switchStream = vi.fn();
    for (let i = 0; i < 5; i++) {
      renderHook(() => useFollowFallback({ room: room(switchStream), animeId: 3, episode: 1, asked, playing: zoko, ready: true, automatic: false }));
    }
    expect(switchStream).toHaveBeenCalledTimes(3);
  });

  describe("with a language picked for the room", () => {
    const pt = { language: "pt" as const, kind: "sub" as const, version: 4 };
    const kaa = { source: "kaa", lang: "sub" as const };
    const base = { episode: 1, asked, playing: asked, ready: true, automatic: false };

    it("waits for the check, then moves to the stream that has the language", () => {
      const switchStream = vi.fn();
      const { result, rerender } = renderHook(
        ({ better }: { better: typeof kaa | undefined }) =>
          useFollowFallback({ ...base, room: room(switchStream, pt), animeId: 4, playing: zoko, language: { lost: true, better } }),
        { initialProps: { better: undefined as typeof kaa | undefined } },
      );
      expect(result.current).toBe(true);
      expect(switchStream).not.toHaveBeenCalled();
      rerender({ better: kaa });
      expect(switchStream).toHaveBeenCalledExactlyOnceWith(kaa, pt);
    });

    it("moves when the room's own stream plays without the language, and says why", () => {
      const switchStream = vi.fn();
      renderHook(() => useFollowFallback({ ...base, room: room(switchStream, pt), animeId: 5, language: { lost: true, better: kaa } }));
      expect(switchStream).toHaveBeenCalledWith(kaa, pt);
      expect(recentFollow(5, 1)).toEqual({ why: "language", from: asked, to: kaa });
    });

    it("stays when no stream has it, and never goes back to one that failed", () => {
      const switchStream = vi.fn();
      const none = renderHook(() => useFollowFallback({ ...base, room: room(switchStream, pt), animeId: 6, language: { lost: true, better: null } }));
      expect(none.result.current).toBe(false);
      expect(switchStream).not.toHaveBeenCalled();

      // kaa fails and zoko answers; from zoko the check still names kaa.
      renderHook(() =>
        useFollowFallback({ ...base, room: room(switchStream, pt), animeId: 6, asked: kaa, playing: zoko, language: { lost: true, better: kaa } }),
      );
      expect(switchStream).toHaveBeenCalledExactlyOnceWith(zoko, pt);
      const back = renderHook(() =>
        useFollowFallback({ ...base, room: room(switchStream, pt), animeId: 6, asked: zoko, playing: zoko, language: { lost: true, better: kaa } }),
      );
      expect(back.result.current).toBe(false);
      expect(switchStream).toHaveBeenCalledTimes(1);
    });

    it("moves on when nothing could play what the room asked for", () => {
      const switchStream = vi.fn();
      renderHook(() =>
        useFollowFallback({ ...base, ready: false, failed: true, room: room(switchStream, pt), animeId: 7, language: { lost: false, better: kaa } }),
      );
      expect(switchStream).toHaveBeenCalledWith(kaa, pt);
    });
  });
});
