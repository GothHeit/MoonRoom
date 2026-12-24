import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { audioToKeep, useRoomTracks } from "./useRoomTracks";

const pt = { language: "pt" as const, kind: "sub" as const, version: 2 };

describe("useRoomTracks", () => {
  it("starts on the room's language, else on what the viewer saved", () => {
    const { result, rerender } = renderHook(({ language }) => useRoomTracks(language, "en"), {
      initialProps: { language: null as typeof pt | null },
    });
    expect([result.current.audio, result.current.subtitleLang]).toEqual([undefined, "en"]);
    rerender({ language: pt });
    expect([result.current.audio, result.current.subtitleLang]).toEqual(["original", "pt-BR"]);
  });

  it("keeps a viewer's own subtitles until the host picks again", () => {
    const { result, rerender } = renderHook(({ language }) => useRoomTracks(language, null), { initialProps: { language: pt } });
    act(() => result.current.keepOwn({ subs: "en" }));
    act(() => result.current.keepOwn({ audio: "pt" }));
    expect([result.current.audio, result.current.subtitleLang]).toEqual(["pt", "en"]);
    rerender({ language: { ...pt, version: 5 } });
    expect([result.current.audio, result.current.subtitleLang]).toEqual(["original", "pt-BR"]);
  });

  it("only keeps audio the API can look for", () => {
    expect(["jpn", "ja", "pt-BR", "por", "und", "", undefined, "Track 1"].map(audioToKeep)).toEqual([
      "original", "original", "pt", "pt", undefined, undefined, undefined, undefined,
    ]);
  });
});
