import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { LanguageChoice, NowPlaying } from "@/components/player/languageMenu";

import { useRoomLanguage } from "./useRoomLanguage";
import type { RoomBinding } from "./useRoomSync";

const calls = { chooseAudio: vi.fn(), showSubtitle: vi.fn(), startOn: vi.fn(), retry: vi.fn() };
beforeEach(() => Object.values(calls).forEach((fn) => fn.mockReset()));

const asked = { source: "anizone", lang: "sub" as const };
const TRACKS: NowPlaying = {
  ...asked,
  audioTracks: [
    { id: 0, lang: "ja" },
    { id: 1, lang: "en" },
  ],
  audioTrack: 0,
  subtitles: [{ lang: "en" }, { lang: "pt-BR" }],
  subtitle: 0,
};
const NONE: LanguageChoice = { language: "pt", kind: "dub", state: "none", partial: false };

type Picked = RoomBinding["language"];
const pick = (language: "pt" | "en", kind: "sub" | "dub", version: number): Picked => ({ language, kind, version });

function setup(first: Picked, now = TRACKS, choices: LanguageChoice[] | null = [NONE]) {
  return renderHook(
    ({ language, loaded }: { language: Picked; loaded: boolean }) =>
      useRoomLanguage({ ...calls, room: { language } as RoomBinding, asked, loaded, now, choices, failed: false }),
    { initialProps: { language: first, loaded: true } },
  );
}

describe("useRoomLanguage", () => {
  it("changes only the tracks when the stream carries the language", () => {
    const { rerender } = setup(null);
    rerender({ language: pick("pt", "sub", 3), loaded: true });
    expect(calls.showSubtitle).toHaveBeenLastCalledWith(1);
    expect(calls.startOn).toHaveBeenLastCalledWith("pt-BR");
    rerender({ language: pick("en", "dub", 4), loaded: true });
    expect(calls.chooseAudio).toHaveBeenCalledExactlyOnceWith(1);
    expect(calls.showSubtitle).toHaveBeenLastCalledWith(-1);
    expect(calls.retry).not.toHaveBeenCalled();
  });

  it("leaves the viewer's tracks alone until the next pick", () => {
    const { rerender } = setup(pick("pt", "sub", 3));
    rerender({ language: pick("pt", "sub", 3), loaded: true });
    expect(calls.showSubtitle).not.toHaveBeenCalled();
    rerender({ language: pick("pt", "sub", 9), loaded: true });
    expect(calls.showSubtitle).toHaveBeenCalledWith(1);
  });

  it("follows a pick made while the stream was loading, once it is in", () => {
    const { rerender } = setup(null);
    rerender({ language: pick("pt", "sub", 3), loaded: false });
    expect(calls.showSubtitle).not.toHaveBeenCalled();
    rerender({ language: pick("pt", "sub", 3), loaded: true });
    expect(calls.showSubtitle).toHaveBeenCalledWith(1);
  });

  it("asks for the stream again when it lacks the tracks", () => {
    const { rerender } = setup(null, { ...TRACKS, subtitles: [{ lang: "en" }] });
    rerender({ language: pick("pt", "sub", 3), loaded: true });
    expect(calls.retry).toHaveBeenCalledOnce();
    expect(calls.startOn).toHaveBeenCalledWith("pt-BR");
  });

  it("names the stream that has a lost language, and says when none does", () => {
    const lost = (choices: LanguageChoice[] | null) => setup(pick("pt", "dub", 3), TRACKS, choices).result.current;
    expect(lost(null)).toEqual({ lost: true, better: undefined, unavailable: false });
    expect(lost([{ ...NONE, state: "ready", source: "kaa", lang: "dub" }])).toEqual({
      lost: true,
      better: { source: "kaa", lang: "dub" },
      unavailable: false,
    });
    expect(lost([NONE])).toEqual({ lost: true, better: null, unavailable: true });
    // Some source was still answering: it may turn up yet.
    expect(lost([{ ...NONE, partial: true }]).unavailable).toBe(false);
    // The stream the check names is on already; a browser that hides its tracks can't tell.
    expect(lost([{ ...NONE, state: "ready", ...asked }]).lost).toBe(false);
    expect(setup(null).result.current.lost).toBe(false);
  });
});
