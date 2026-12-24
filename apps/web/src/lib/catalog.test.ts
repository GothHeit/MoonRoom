import { describe, expect, it } from "vitest";

import { captionOf, filmFacts, filmTimeLeft, progressFraction, runtimeOf, wideArtOf, type AnimeCard, type ProgressOut } from "./catalog";

const progress = (over: Partial<ProgressOut>): ProgressOut => ({
  anime_id: 1,
  episode: 1,
  position_seconds: 0,
  duration_seconds: 100,
  completed: false,
  updated_at: "2026-01-01T00:00:00Z",
  ...over,
});

describe("progressFraction", () => {
  it("is the position over the duration", () => {
    expect(progressFraction(progress({ position_seconds: 25 }))).toBe(0.25);
  });
  it("is full when completed and never above 1", () => {
    expect(progressFraction(progress({ completed: true }))).toBe(1);
    expect(progressFraction(progress({ position_seconds: 500 }))).toBe(1);
  });
  it("shows a sliver when the duration is unknown", () => {
    expect(progressFraction(progress({ duration_seconds: null }))).toBeGreaterThan(0);
  });
});

describe("captionOf", () => {
  it("joins year and score, skipping what is missing", () => {
    const card = { id: 1, title: "x", genres: [], mean: 8.44, start_season: { year: 2024, season: "fall" } } as AnimeCard;
    expect(captionOf(card)).toBe("2024 · ★ 8.4");
    expect(captionOf({ id: 2, title: "y", genres: [] } as AnimeCard)).toBe("");
  });
});

describe("films", () => {
  const film = {
    id: 2_000_000_001,
    title: "Dune",
    genres: [],
    start_season: { year: 2021, season: "winter" },
    main_picture: { medium: "/watch/hls?poster", large: "/watch/hls?poster" },
    film: { runtime_seconds: 9300, backdrop: "/watch/hls?wide", genres: ["Adventure"], local_title: null },
  } as AnimeCard;

  it("shows the length in hours and minutes", () => {
    expect(runtimeOf(9300)).toBe("2h 35min");
    expect(runtimeOf(7200)).toBe("2h");
    expect(runtimeOf(2700)).toBe("45min");
    expect(runtimeOf(5)).toBe("1min");
  });
  it("describes a film by its year and length", () => {
    expect(captionOf(film)).toBe("2021 · 2h 35min");
    expect(filmFacts(film)).toEqual(["2021", "2h 35min", "Adventure"]);
  });
  it("counts what is left from the video, or from the film when the video's length is unknown", () => {
    expect(filmTimeLeft(film.film, { position_seconds: 3600, duration_seconds: 9300 })).toBe("1h 35min");
    expect(filmTimeLeft(film.film, { position_seconds: 3600, duration_seconds: null })).toBe("1h 35min");
    expect(filmTimeLeft(film.film, null)).toBeNull();
  });
  it("fills wide cards with the wide picture and never crops a film's poster", () => {
    const poster = "/api/proxy/watch/hls?poster";
    expect(wideArtOf(film).image).toBe("/api/proxy/watch/hls?wide");
    expect(wideArtOf({ ...film, film: { ...film.film, backdrop: null } })).toEqual({ image: null, poster });
    expect(wideArtOf({ ...film, film: null })).toEqual({ image: poster });
  });
});
