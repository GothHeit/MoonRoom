import { describe, expect, it } from "vitest";

import { capLevel, levelsToDrop, qualityList } from "./qualities";

describe("qualityList", () => {
  it("lists each height once, tallest first, and skips unknown heights", () => {
    expect(qualityList([{ height: 720 }, { height: 1080 }, { height: 0 }, { height: 1080 }])).toEqual([
      { index: 3, height: 1080 },
      { index: 0, height: 720 },
    ]);
  });

  it("offers the H.264 copy when the HEVC of the same height is still listed after failing", () => {
    expect(qualityList([{ height: 1080, videoCodec: "avc1.640028" }, { height: 1080, videoCodec: "hvc1.2.4.L120.B0" }])).toEqual([
      { index: 0, height: 1080 },
    ]);
  });

  it("offers a film's original, not the lighter copy of the same height", () => {
    expect(qualityList([{ height: 1606, videoCodec: "hvc1.2.4.L150.B0" }, { height: 1606, videoCodec: "hvc1.2.4.L153.B0" }])).toEqual([{ index: 1, height: 1606 }]);
  });
});

describe("levelsToDrop", () => {
  it("drops the H.264 copy when an HEVC level is playable", () => {
    expect(levelsToDrop([{ videoCodec: "avc1.640028" }, { videoCodec: "hvc1.2.4.L120.B0" }])).toEqual([0]);
  });

  it("drops nothing when no HEVC level is left", () => {
    expect(levelsToDrop([{ videoCodec: "avc1.640028" }, { videoCodec: undefined }])).toEqual([]);
  });
});

describe("capLevel", () => {
  const levels = [{ height: 360 }, { height: 1080 }, { height: 720 }];

  it("takes the tallest level within the limit", () => {
    expect(capLevel(levels, 720)).toBe(2);
    expect(capLevel(levels, 1080)).toBe(1);
    expect(capLevel(levels, 500)).toBe(0);
  });

  it("takes the smallest level when everything is taller than the limit", () => {
    expect(capLevel([{ height: 1080 }, { height: 720 }], 480)).toBe(1);
  });

  it("keeps both copies of a film within the limit, and only the lighter one above it", () => {
    const film = [{ height: 1606 }, { height: 1606 }];
    expect(capLevel(film, 2160)).toBe(1);
    expect(capLevel(film, 1080)).toBe(0);
  });

  it("does not cap without a limit", () => {
    expect(capLevel(levels, null)).toBe(-1);
    expect(capLevel([], 720)).toBe(-1);
  });
});
