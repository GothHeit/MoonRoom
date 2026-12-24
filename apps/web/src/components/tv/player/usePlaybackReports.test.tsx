import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { REPORT_INTERVAL_MS, usePlaybackReports } from "./usePlaybackReports";

const rates = () => ({ copy: 11_000_000, bandwidth: 18_000_000 });

function video() {
  const v = document.createElement("video");
  Object.defineProperty(v, "currentTime", { value: 100 });
  Object.defineProperty(v, "paused", { value: false });
  Object.defineProperty(v, "buffered", { value: { length: 1, start: () => 90, end: () => 130 } });
  return v;
}

describe("usePlaybackReports", () => {
  const fetchMock = vi.fn();
  const body = (call: number) => JSON.parse(fetchMock.mock.calls[call][1].body);
  beforeEach(() => {
    vi.useFakeTimers();
    fetchMock.mockReset().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("reports buffer, bandwidth, stalls and errors, then starts counting again", () => {
    const v = video();
    const { result } = renderHook(() => usePlaybackReports({ current: v }, 7, rates));
    act(() => {
      v.dispatchEvent(new Event("waiting")); // still starting
      v.dispatchEvent(new Event("playing"));
      v.dispatchEvent(new Event("waiting"));
      vi.advanceTimersByTime(2000);
      v.dispatchEvent(new Event("playing"));
      result.current("bufferStalledError");
      vi.advanceTimersByTime(REPORT_INTERVAL_MS);
    });
    expect(fetchMock.mock.calls[0][0]).toBe("/api/proxy/tv/playback");
    expect(body(0)).toMatchObject({ anime_id: 7, ahead_s: 30, copy_mbps: 11, bandwidth_mbps: 18, stalls: 1, stalled_s: 2 });
    expect(body(0).errors).toEqual({ bufferStalledError: 1 });
    act(() => void vi.advanceTimersByTime(REPORT_INTERVAL_MS));
    expect(body(1)).toMatchObject({ stalls: 0, stalled_s: 0, errors: {} });
  });

  it("doesn't count loading after a jump as a stall", () => {
    const v = video();
    renderHook(() => usePlaybackReports({ current: v }, 7, rates));
    act(() => {
      for (const name of ["playing", "seeking", "waiting", "playing"]) v.dispatchEvent(new Event(name));
      vi.advanceTimersByTime(REPORT_INTERVAL_MS);
    });
    expect(body(0).stalls).toBe(0);
  });

  it("stays quiet for titles that aren't in the library", () => {
    renderHook(() => usePlaybackReports({ current: video() }, null, rates));
    act(() => void vi.advanceTimersByTime(REPORT_INTERVAL_MS * 3));
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
