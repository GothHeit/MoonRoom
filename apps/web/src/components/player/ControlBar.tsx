"use client";

import type { CSSProperties } from "react";
import { useTranslations } from "next-intl";

import { PlayerIcon } from "./icons";
import { formatTime } from "./progress";
import { SEEK_STEP } from "./usePlayerKeys";

export const iconButton =
  "press flex h-11 w-11 items-center justify-center rounded-full text-fg hover:bg-white/10 active:bg-white/10";

// The dark fade behind the header and the controls, so both read over a bright picture.
export const fade = "pointer-events-none absolute inset-x-0 from-black/90 via-black/70 via-50% to-transparent";

type Props = {
  current: number;
  duration: number;
  playing: boolean;
  muted: boolean;
  volume: number;
  fullscreen: boolean;
  settingsOpen: boolean;
  /** False when the settings would have no rows; the button stays out then. */
  hasSettings?: boolean;
  hasNext: boolean;
  /** Upright, the picture is a short strip (a room with its chat open): no space for playback
   * buttons over it, so the bar keeps them even on touch screens. */
  strip?: boolean;
  /** The end card is up and takes the place of the buttons over the picture: play, which starts
   * the episode again, moves to the bar. */
  ended?: boolean;
  /** Present only where AirPlay exists and a link for the receiver is ready. */
  airPlay?: { active: boolean; open: () => void } | null;
  /** The episode's comments button; absent where there is none (in a room). `fresh` marks
   * that friends commented. */
  comments?: { open: boolean; fresh: boolean; onToggle: () => void } | null;
  /** What language is playing, as a shortcut to the Language menu; absent when there is none. */
  language?: { label: string; onOpen: () => void } | null;
  onSeekTo: (seconds: number) => void;
  onTogglePlay: () => void;
  onSeekBy: (delta: number) => void;
  onToggleMute: () => void;
  onVolume: (volume: number) => void;
  onToggleSettings: () => void;
  onNext: () => void;
  onToggleFullscreen: () => void;
};

/** Playback buttons over the middle of the picture, on touch screens only; a mouse gets them in
 * the bar. While the video loads, the spinner takes the place of the play icon. */
export function CenterControls({ playing, waiting, strip, onTogglePlay, onSeekBy }: Pick<Props, "playing" | "strip" | "onTogglePlay" | "onSeekBy"> & { waiting: boolean }) {
  const t = useTranslations("player");
  const jump = "press pointer-events-auto flex h-14 w-14 items-center justify-center rounded-full bg-black/40 text-fg active:bg-black/70";
  return (
    <div
      className={`absolute inset-0 hidden items-center justify-center gap-9 sm:gap-16 short:pb-10 ${strip ? "pointer-coarse:landscape:flex" : "pointer-coarse:flex"}`}
    >
      <button type="button" onClick={() => onSeekBy(-SEEK_STEP)} aria-label={t("rewind")} className={jump}>
        <PlayerIcon name="rewind" size={30} />
      </button>
      <button
        type="button"
        onClick={onTogglePlay}
        aria-label={playing ? t("pause") : t("play")}
        className="press pointer-events-auto flex h-[4.5rem] w-[4.5rem] items-center justify-center rounded-full bg-black/60 text-fg active:bg-black/80"
      >
        {!waiting && <PlayerIcon name={playing ? "pause" : "play"} size={38} />}
      </button>
      <button type="button" onClick={() => onSeekBy(SEEK_STEP)} aria-label={t("forward")} className={jump}>
        <PlayerIcon name="forward" size={30} />
      </button>
    </div>
  );
}

/** The seek bar and the buttons under it. */
export function ControlBar(props: Props) {
  const { current, duration, playing, muted, volume, fullscreen, settingsOpen, hasNext, airPlay, comments } = props;
  const t = useTranslations("player");
  const tc = useTranslations("comments");
  const playback = props.strip ? "pointer-coarse:landscape:hidden" : "pointer-coarse:hidden";
  // Until the stream says how long it is, "0:00 / 0:00" reads as frozen: keep the row's
  // space so nothing moves, but show it only once the length is known.
  const known = Number.isFinite(duration) && duration > 0;
  return (
    <div className="pointer-events-auto relative isolate px-4 pb-[max(1rem,env(safe-area-inset-bottom))] pt-10 sm:px-8">
      <div className={`${fade} bottom-0 -z-10 h-[calc(9rem+env(safe-area-inset-bottom))] bg-gradient-to-t [@media(min-height:32rem)]:h-[calc(12rem+env(safe-area-inset-bottom))]`} />
      <div
        aria-hidden={!known}
        className={`flex items-center gap-3 text-xs tabular-nums text-fg ${known ? "" : "invisible"}`}
      >
        <span>{formatTime(current)}</span>
        <input
          type="range"
          aria-label={t("seek")}
          aria-valuetext={`${formatTime(current)} / ${formatTime(duration)}`}
          min={0}
          max={duration || 0}
          step={1}
          value={Math.min(current, duration || 0)}
          onChange={(e) => props.onSeekTo(Number(e.target.value))}
          className="seek h-1 flex-1 cursor-pointer text-accent accent-accent"
          style={{ "--seek": `${duration ? Math.min(100, (current / duration) * 100) : 0}%` } as CSSProperties}
        />
        <span>{formatTime(duration)}</span>
      </div>
      {/* On touch screens playback sits over the picture (CenterControls) and the volume is left to
          the device's own buttons, so one row fits the rest even on the narrowest phone, AirPlay
          included. The language goes to the left edge there: it appears after the others, and
          nothing moves when it does. */}
      <div className="mt-2 flex flex-wrap items-center gap-0 sm:gap-2 pointer-coarse:-mx-2.5">
        <button
          type="button"
          onClick={props.onTogglePlay}
          aria-label={playing ? t("pause") : t("play")}
          className={`${iconButton} ${props.ended ? "" : playback}`}
        >
          <PlayerIcon name={playing ? "pause" : "play"} />
        </button>
        <button
          type="button"
          onClick={() => props.onSeekBy(-SEEK_STEP)}
          aria-label={t("rewind")}
          className={`${iconButton} ${playback}`}
        >
          <PlayerIcon name="rewind" />
        </button>
        <button
          type="button"
          onClick={() => props.onSeekBy(SEEK_STEP)}
          aria-label={t("forward")}
          className={`${iconButton} ${playback}`}
        >
          <PlayerIcon name="forward" />
        </button>
        <button
          type="button"
          onClick={props.onToggleMute}
          aria-label={muted ? t("unmute") : t("mute")}
          className={`${iconButton} max-sm:hidden pointer-coarse:hidden`}
        >
          <PlayerIcon name={muted || volume === 0 ? "muted" : "volume"} />
        </button>
        <input
          type="range"
          aria-label={t("volume")}
          min={0}
          max={1}
          step={0.05}
          value={muted ? 0 : volume}
          onChange={(e) => props.onVolume(Number(e.target.value))}
          className="hidden w-24 cursor-pointer accent-accent md:block pointer-coarse:hidden"
        />
        <span className="flex-1" />
        {props.language && (
          <button
            type="button"
            onClick={props.language.onOpen}
            aria-label={`${t("language.title")}: ${props.language.label}`}
            className="press flex h-11 min-w-11 items-center justify-center gap-2 rounded-full px-2.5 text-fg hover:bg-white/10 pointer-coarse:order-first"
          >
            <PlayerIcon name="language" />
            <span className="hidden text-sm font-bold lg:inline pointer-coarse:sm:inline">{props.language.label}</span>
          </button>
        )}
        {comments && (
          <button
            type="button"
            onClick={comments.onToggle}
            aria-label={comments.fresh ? tc("buttonNew") : tc("button")}
            aria-expanded={comments.open}
            className={`${iconButton} relative`}
          >
            <PlayerIcon name="chat" />
            {comments.fresh && <span aria-hidden="true" className="absolute right-2 top-2 h-2 w-2 rounded-full bg-accent" />}
          </button>
        )}
        {airPlay && (
          <button
            type="button"
            onClick={airPlay.open}
            aria-label={t("airplay")}
            aria-pressed={airPlay.active}
            className={`${iconButton} ${airPlay.active ? "text-accent" : ""}`}
          >
            <PlayerIcon name="airplay" />
          </button>
        )}
        {props.hasSettings !== false && (
          <button
            type="button"
            onClick={props.onToggleSettings}
            aria-label={t("settings.title")}
            aria-expanded={settingsOpen}
            className={iconButton}
          >
            <PlayerIcon name="settings" />
          </button>
        )}
        {hasNext && (
          <button
            type="button"
            onClick={props.onNext}
            aria-label={t("next")}
            className="press flex h-11 items-center gap-2 min-w-11 justify-center rounded-full px-2.5 text-fg hover:bg-white/10 lg:px-4 pointer-coarse:px-2.5"
          >
            <PlayerIcon name="next" />
            <span className="hidden text-sm font-bold lg:inline pointer-coarse:hidden">{t("nextShort")}</span>
          </button>
        )}
        <button
          type="button"
          onClick={props.onToggleFullscreen}
          aria-label={fullscreen ? t("exitFullscreen") : t("fullscreen")}
          className={iconButton}
        >
          <PlayerIcon name={fullscreen ? "exitFullscreen" : "fullscreen"} />
        </button>
      </div>
      <p className="sr-only">{t("shortcuts")}</p>
    </div>
  );
}
