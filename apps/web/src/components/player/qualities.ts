import type { Quality } from "./SettingsMenu";

/**
 * One menu entry per height, tallest first. A library title can have the same height twice. An
 * original HEVC and its H.264 copy: the first is kept, which is the H.264 one when both are still
 * here, since the HEVC is then the one this device failed to play. A film and its lighter copy,
 * in the same codec and lightest first: the last is kept, so picking its quality means the original.
 */
export function qualityList(levels: { height: number; videoCodec?: string }[]): Quality[] {
  const codec = (level: { videoCodec?: string }) => level.videoCodec?.split(".")[0];
  const kept = new Map<number, { index: number; codec?: string }>();
  for (const [index, level] of levels.entries()) {
    const other = kept.get(level.height);
    if (level.height > 0 && (!other || other.codec === codec(level))) kept.set(level.height, { index, codec: codec(level) });
  }
  return [...kept].map(([height, { index }]) => ({ index, height })).sort((a, b) => b.height - a.height);
}

/**
 * The level automatic quality may not go above, for a viewer who set a limit: the tallest one
 * within it, or the smallest there is when everything is taller. -1 (no cap) without a limit.
 * Levels come lightest first, so of two copies with the same height the limit falls on the
 * heavier one, leaving both to choose from; when everything is taller, on the lighter one.
 */
export function capLevel(levels: { height: number }[], limit: number | null): number {
  if (!limit || levels.length === 0) return -1;
  let best = -1;
  for (const [i, level] of levels.entries()) {
    if (level.height <= 0) continue;
    const better =
      best < 0 ||
      (level.height <= limit
        ? levels[best].height > limit || level.height >= levels[best].height
        : levels[best].height > limit && level.height < levels[best].height);
    if (better) best = i;
  }
  return best;
}

const HEVC = /^(hvc1|hev1)\./;

/**
 * Indexes to drop so the original HEVC plays when the device can decode it: both copies have
 * the same height, so left alone hls.js picks between them by bitrate alone. Nothing is
 * dropped when no HEVC level survived hls.js's codec check.
 */
export function levelsToDrop(levels: { videoCodec?: string }[]): number[] {
  if (!levels.some((l) => HEVC.test(l.videoCodec ?? ""))) return [];
  return levels.flatMap((l, i) => (HEVC.test(l.videoCodec ?? "") ? [] : [i]));
}
