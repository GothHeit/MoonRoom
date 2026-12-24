import { act, renderHook, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import player from "../../../messages/en/player.json";
import sources from "../../../messages/en/sources.json";

const post = vi.fn();
const get = vi.fn();
const put = vi.fn();
const patch = vi.fn();
vi.mock("@/lib/api", () => ({ api: { POST: post, GET: get, PATCH: patch, PUT: put } }));

const { useLanguageSwitch } = await import("./useLanguageSwitch");
const { RECHECK_MS } = await import("./useLanguages");

type Asked = Parameters<typeof useLanguageSwitch>[0]["asked"];

const CHOICES = [
  { language: "pt", kind: "sub", state: "ready", partial: false, source: "animesdigital", lang: "sub", resolution: 720 },
  { language: "pt", kind: "dub", state: "none", partial: false },
  { language: "en", kind: "sub", state: "ready", partial: false, source: "zoko", lang: "sub", resolution: 1080 },
  { language: "en", kind: "dub", state: "ready", partial: false, source: "zoko", lang: "dub", resolution: 1080 },
];

const messages = { player: { ...player.player, ...sources.player } };
const wrapper = ({ children }: { children: ReactNode }) => (
  <NextIntlClientProvider locale="en" messages={messages}>
    {children}
  </NextIntlClientProvider>
);

const ZOKO: Asked = { source: "zoko", lang: "sub", subs: null };

function setup(reload = vi.fn(), { asked = ZOKO, restart = vi.fn(), pickForRoom }: Partial<Pick<Parameters<typeof useLanguageSwitch>[0], "asked" | "restart" | "pickForRoom">> = {}) {
  const hook = renderHook(
    () =>
      useLanguageSwitch({
        animeId: 1,
        episode: 3,
        enabled: true,
        loaded: true,
        now: { audioTracks: [], audioTrack: -1, subtitles: [{ lang: "en" }], subtitle: 0, source: "zoko", lang: "sub" },
        heights: [],
        chooseAudio: vi.fn(),
        chooseSubtitle: vi.fn(),
        showSubtitle: vi.fn(),
        position: () => 42,
        reload,
        asked,
        restart,
        pickForRoom,
        onPicked: vi.fn(),
      }),
    { wrapper },
  );
  return hook;
}

beforeEach(() => {
  post.mockReset();
  get.mockReset().mockResolvedValue({ data: CHOICES });
  put.mockReset().mockResolvedValue({});
  patch.mockReset().mockResolvedValue({});
});

describe("useLanguageSwitch", () => {
  it("shows each choice with what plays it, and what is on now", async () => {
    const { result } = setup();
    await waitFor(() => expect(result.current.offered).toBe(true));
    expect(result.current.label).toBe("English · Subtitled");
    const rows = result.current.rows();
    expect(rows.map((r) => [r.key, r.detail, r.disabled, r.checked])).toEqual([
      ["pt-sub", "720p · Animes Digital", false, false],
      ["pt-dub", "Not available for this episode", true, false],
      ["en-sub", "1080p · Zoko", false, true],
      ["en-dub", "1080p · Zoko", false, false],
    ]);
  });

  it("resolves the other stream first, then reloads onto it at the same moment", async () => {
    post.mockResolvedValue({ data: { source: "animesdigital", lang: "sub" } });
    const reload = vi.fn();
    const { result } = setup(reload);
    await waitFor(() => expect(result.current.offered).toBe(true));
    await act(async () => result.current.rows()[0].onPick());
    expect(post).toHaveBeenCalledWith("/watch/{source}/{anime_id}/episodes/{episode}/play", {
      params: { path: { source: "animesdigital", anime_id: 1, episode: 3 }, query: { lang: "sub", audio: "original" } },
    });
    expect(patch).toHaveBeenCalledWith("/me", { body: { subtitle_lang: "pt-BR" } });
    expect(reload).toHaveBeenCalledWith("/watch/animesdigital/1/3?t=42&audio=original&subs=pt-BR");
  });

  it("stays and says so when the other stream doesn't start, or another source answers", async () => {
    post.mockResolvedValue({ data: { source: "zoko", lang: "sub" } });
    const reload = vi.fn();
    const { result } = setup(reload);
    await waitFor(() => expect(result.current.offered).toBe(true));
    await act(async () => result.current.rows()[0].onPick());
    expect(reload).not.toHaveBeenCalled();
    // Nothing was saved either: the next episode keeps the language that works.
    expect(put).not.toHaveBeenCalled();
    expect(patch).not.toHaveBeenCalled();
    expect(result.current.notice).toEqual({ text: "Portuguese · Subtitled didn’t start. You’re still on what you had.", busy: false });
  });

  it("doesn't pull back a viewer who left while the switch was loading", async () => {
    let answer: (value: unknown) => void = () => undefined;
    post.mockReturnValue(new Promise((resolve) => (answer = resolve)));
    const reload = vi.fn();
    const { result, unmount } = setup(reload);
    await waitFor(() => expect(result.current.offered).toBe(true));
    act(() => result.current.rows()[0].onPick());
    unmount();
    await act(async () => answer({ data: { source: "animesdigital", lang: "sub" } }));
    expect(patch).toHaveBeenCalledWith("/me", { body: { subtitle_lang: "pt-BR" } });
    expect(reload).not.toHaveBeenCalled();
  });

  it("starts the stream again when the pick is already this page's address", async () => {
    post.mockResolvedValue({ data: { source: "animesdigital", lang: "sub" } });
    const reload = vi.fn();
    const restart = vi.fn();
    const asked: Asked = { source: "animesdigital", lang: "sub", audio: "original", subs: "pt-BR" };
    const { result } = setup(reload, { asked, restart });
    await waitFor(() => expect(result.current.offered).toBe(true));
    await act(async () => result.current.rows()[0].onPick());
    expect(restart).toHaveBeenCalledWith("pt-BR");
    expect(reload).not.toHaveBeenCalled();
    expect(result.current.notice).toBeNull();
  });

  it("hands a host's pick to the room once its stream is up, saving nothing as theirs", async () => {
    post.mockResolvedValue({ data: { source: "animesdigital", lang: "sub" } });
    const reload = vi.fn();
    const pickForRoom = vi.fn().mockResolvedValue(undefined);
    const { result } = setup(reload, { pickForRoom });
    await waitFor(() => expect(result.current.offered).toBe(true));
    await act(async () => result.current.rows()[0].onPick());
    expect(pickForRoom).toHaveBeenCalledWith({ source: "animesdigital", lang: "sub" }, expect.objectContaining({ language: "pt", kind: "sub" }));
    // What the loaded stream carries needs no other stream.
    post.mockClear();
    await act(async () => result.current.rows()[2].onPick());
    expect(pickForRoom).toHaveBeenLastCalledWith({ source: "zoko", lang: "sub" }, expect.objectContaining({ language: "en", kind: "sub" }));
    expect([post, reload, put, patch].map((fn) => fn.mock.calls.length)).toEqual([0, 0, 0, 0]);
    expect(result.current.notice).toBeNull();
  });

  it("says what is playing before the check has answered", () => {
    get.mockReturnValue(new Promise(() => undefined));
    const { result } = setup();
    expect(result.current.label).toBe("English · Subtitled");
    expect(result.current.rows().map((r) => r.checked)).toEqual([false, false, true, false]);
  });

  it("asks again while some source was still answering", async () => {
    vi.useFakeTimers();
    try {
      get.mockResolvedValueOnce({ data: CHOICES.map((c) => ({ ...c, partial: true, ...(c.language === "pt" ? { state: "none", source: null } : {}) })) });
      const { result } = setup();
      await act(async () => vi.advanceTimersByTimeAsync(0));
      expect(result.current.rows()[0].disabled).toBe(true);
      await act(async () => vi.advanceTimersByTimeAsync(RECHECK_MS[0]));
      expect(result.current.rows()[0].disabled).toBe(false);
      await act(async () => vi.advanceTimersByTimeAsync(600_000));
      expect(get).toHaveBeenCalledTimes(2);
    } finally {
      vi.useRealTimers();
    }
  });
});
