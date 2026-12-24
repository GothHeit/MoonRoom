"use client";

import { errorCode } from "@app/api-client";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";

import { useToast } from "@/components/ui/Toast";
import { Link, useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api";
import { isLibraryTitle } from "@/lib/catalog";
import { AUTO_SOURCE, onwardStream } from "@/lib/pick-stream";
import { warmPlayback } from "@/lib/warm-playback";
import { watchHref, type Lang, type StreamChoice } from "@/lib/watch-target";

import { CommentsPanel } from "@/components/comments/CommentsPanel";
import { usePartSummary } from "@/components/comments/usePartSummary";
import { RoomNotices } from "@/components/room/RoomNotices";
import { recentFollow, useFollowFallback } from "@/components/room/useFollowFallback";
import { useRoomLanguage } from "@/components/room/useRoomLanguage";
import { audioToKeep } from "@/components/room/useRoomTracks";
import { useRoomSync, type RoomBinding } from "@/components/room/useRoomSync";

import { useAutoNext } from "./autoNext";
import { CenterControls, ControlBar, fade, iconButton } from "./ControlBar";
import { DroppedPrompt } from "./DroppedPrompt";
import { EndCard } from "./EndCard";
import { ErrorPanel, errorKey } from "./ErrorPanel";
import { PlayerIcon } from "./icons";
import { languageName, trackNames } from "./languages";
import { SettingsMenu } from "./SettingsMenu";
import { moveLabels, sameStream, streamLabel, type StreamNames } from "./streams";
import { activeSkip } from "./skips";
import { AssSubtitles } from "./AssSubtitles";
import { SubtitleOverlay } from "./SubtitleOverlay";
import type { SubtitleStyle } from "./subtitleStyle";
import { useCastLink } from "./useCastLink";
import { useHls } from "./useHls";
import { useLanguageSwitch } from "./useLanguageSwitch";
import { warmLanguages } from "./useLanguages";
import { usePlayback } from "./usePlayback";
import { usePlayerKeys } from "./usePlayerKeys";
import { useDroppedPrompt } from "./useDroppedPrompt";
import { useProgressSaver } from "./useProgressSaver";
import { useSkips } from "./useSkips";
import { useSpokenName } from "./useSpokenName";
import { useSubtitles } from "./useSubtitles";
import { useVideoControls } from "./useVideoControls";

export type { Lang };

type Props = {
  source: string;
  animeId: number;
  episode: number;
  title: string;
  /** Sorted episode numbers the source has, used for the next episode. May be empty. */
  episodes: number[];
  lang: Lang;
  /** Audio to start on for this play ("original" or a dub's language), set by the Language menu
   * or by the room. */
  audio?: string;
  /** Seconds to start from: the saved position, or where a source or sub/dub switch left off. */
  startAt: number;
  /** Saved subtitle choice: a language code, "off", or null for automatic. */
  subtitleLang: string | null;
  /** Saved look of the subtitles. */
  subtitleStyle: SubtitleStyle;
  /** Whether the skip intro, recap and credits buttons are offered. */
  showSkips: boolean;
  /** Set when watching together: the room drives playback and picks the next episode. */
  room?: RoomBinding;
};

const SPEEDS = [0.5, 0.75, 1, 1.25, 1.5, 2];
const HIDE_CONTROLS_MS = 3000;
export const NEXT_COUNTDOWN = 10;
// How long before the end the next episode is resolved, so auto-next starts at once.
const WARM_NEXT_SECONDS = 180;
// The skip button rests in the bottom corner and rides up above the controls when they show.
// Captions keep clear of it in both places, so the two never share a line.
const SKIP_REST = "max(1.5rem, env(safe-area-inset-bottom))";
const SKIP_CAPTIONS = { resting: `calc(${SKIP_REST} + 3.5rem)`, controls: `calc(${SKIP_REST} + 9rem)` };
// Room for the controls under the captions; a phone held sideways has less to give, and its play
// button sits right above.
const CAPTIONS_CLEAR = "var(--captions-clear, 9rem)";

export function Player(props: Props) {
  const { source, animeId, episode, title, episodes, lang, startAt, subtitleLang, room, showSkips } = props;
  const film = isLibraryTitle(animeId);
  const t = useTranslations("player");
  const spoken = useSpokenName();
  const locale = useLocale();
  const router = useRouter();
  const toast = useToast();
  // Full screen goes to the watch layout's stage around this, which outlives the episode,
  // so it survives auto-next.
  const stage = useRef<HTMLDivElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const started = useRef(false);
  const hideTimer = useRef<ReturnType<typeof setTimeout>>(undefined);

  const playback = usePlayback(source, animeId, episode, lang, props.audio);
  const { attempt, url, kind, tracks, fonts, answered, answeredLang, ownSkips, defaultAudio, maxHeight, error, setError } = playback;
  const [settingsOpen, setSettingsOpen] = useState(false);
  // The list the settings open on: the language button opens the Language menu directly.
  const [settingsView, setSettingsView] = useState<"main" | "language">("main");
  // Every source and sub/dub that has this episode, for the source menu.
  const [streams, setStreams] = useState<StreamChoice[]>([]);
  // The menu is only asked for once the stream has loaded (or failed, or the menu is opened),
  // so it never competes with starting the stream.
  const [askStreams, setAskStreams] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [waiting, setWaiting] = useState(true);
  const [current, setCurrent] = useState(startAt);
  const [duration, setDuration] = useState(0);
  const [volume, setVolume] = useState(1);
  const [muted, setMuted] = useState(false);
  const [rate, setRate] = useState(1);
  const [active, setActive] = useState(true);
  const [ended, setEnded] = useState(false);
  const [countdown, setCountdown] = useState<number | null>(null);
  const [commentsOpen, setCommentsOpen] = useState(false);
  const autoNext = useAutoNext();
  // A room has its own chat, so its viewers get no comments button. Asked again once the
  // episode ends, when its comments open for the viewer.
  const commentScope = room ? null : ({ kind: "episode", animeId, episode } as const);
  const commentSummary = usePartSummary(commentScope, ended);
  const tc = useTranslations("comments");

  const playbackRetry = playback.retry;
  const retry = useCallback(() => {
    started.current = false;
    playbackRetry();
  }, [playbackRetry]);
  const failPlayback = useCallback(() => setError("playback_failed"), [setError]);
  const subtitles = useSubtitles(tracks, subtitleLang, props.subtitleStyle);
  const { selected, styled, style } = subtitles;
  // A link a receiver can fetch on its own, kept ready only where AirPlay exists.
  const castUrl = useCastLink(url !== null, answered, animeId, episode, answeredLang, kind, selected);
  const hls = useHls({ video, url, kind, defaultAudio, maxHeight, castUrl, onRetry: retry, onFail: failPlayback });
  const controls = useVideoControls(video, stage, !!url);
  const { fullscreen, togglePlay, toggleFullscreen, toggleMute, seekBy, changeVolume } = controls;

  const subtitleNames = trackNames(tracks, locale);
  const names: StreamNames = { has: (key) => t.has(key), t: (key, values) => t(key, values) };
  // What is playing, and what the viewer picked: they differ when the API chooses (automatic) or
  // when the picked source failed and another answered.
  const playingFrom: StreamChoice = { source: answered, lang: answeredLang };
  const automatic = source === AUTO_SOURCE;
  const picked: StreamChoice = automatic ? { source, lang } : playingFrom;
  const playingName = streamLabel(names, playingFrom);
  // In a room only the host moves everyone to another stream.
  const canSwitchStream = !room || room.switchStream !== undefined;
  // Set when the room just moved here because its stream couldn't play: said once, over the video.
  const [moved] = useState(() => recentFollow(animeId, episode));
  const audioNames = hls.audioTracks.map((a) => ({ ...a, label: languageName(a.lang, locale) ?? a.label }));

  // The audio the viewer picks is the one they will want next time: the automatic choice and
  // every stream that carries it start there.
  const chooseAudio = (id: number) => {
    hls.chooseAudio(id);
    const lang = hls.audioTracks.find((a) => a.id === id)?.lang;
    if (lang) void api.PUT("/watch/preferences", { body: { audio_lang: lang } }).catch(() => undefined);
    const audio = audioToKeep(lang);
    if (audio) room?.keepOwnTracks({ audio });
  };
  const chooseSubtitle = (index: number) => {
    subtitles.chooseTrack(index);
    const lang = index < 0 ? "off" : tracks[index]?.lang;
    if (lang && lang !== "und") room?.keepOwnTracks({ subs: lang });
  };

  const next = episodes.find((e) => e > episode);
  const { source: nextSource, lang: nextLang } = onwardStream({ source, lang }, props.audio);
  // Near the end, have the API resolve the next episode so pressing next (or auto-next) is quick.
  const nearEnd = next !== undefined && duration > 0 && current > Math.max(duration - WARM_NEXT_SECONDS, duration / 2);
  useEffect(() => {
    if (nearEnd && next !== undefined) {
      warmPlayback(nextSource, animeId, next, nextLang);
      // A room's guests have no Language menu to fill.
      if (canSwitchStream) warmLanguages(animeId, next);
    }
  }, [nearEnd, nextSource, animeId, next, nextLang, canSwitchStream]);
  const backHref = `/anime/${animeId}`;
  const dropped = useDroppedPrompt(animeId);
  const { save, onTime } = useProgressSaver(video, animeId, episode, dropped.check);
  const sync = useRoomSync(
    {
      read: () => {
        const v = video.current;
        if (!v || v.readyState < 1) return null;
        const wireless = (v as HTMLVideoElement & { webkitCurrentPlaybackTargetIsWireless?: boolean })
          .webkitCurrentPlaybackTargetIsWireless;
        return { currentTime: v.currentTime, paused: v.paused, playbackRate: v.playbackRate, seeking: v.seeking, ended: v.ended, wireless: wireless === true };
      },
      seek: (seconds) => {
        if (video.current) video.current.currentTime = seconds;
      },
      play: () => video.current?.play() ?? Promise.resolve(),
      pause: () => video.current?.pause(),
      setRate: (rate) => {
        if (video.current) video.current.playbackRate = rate;
      },
    },
    room,
  );

  const wantStreams = askStreams || settingsOpen || error !== null;
  const streamsAsked = useRef(false);
  useEffect(() => {
    if (!wantStreams || streamsAsked.current) return;
    let cancelled = false;
    api
      .GET("/watch/options/{anime_id}/{episode}", { params: { path: { anime_id: animeId, episode } } })
      .then(({ data }) => {
        if (cancelled || !data) return;
        streamsAsked.current = true;
        setStreams(data);
      })
      // Without the list the menu just has nothing to switch to.
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [animeId, episode, wantStreams]);

  // The Language menu. In a room only the host has it, and a pick moves everyone.
  const now = { audioTracks: hls.audioTracks, audioTrack: hls.audioTrack, subtitles: tracks, subtitle: selected, source: answered, lang: answeredLang };
  const language = useLanguageSwitch({
    animeId,
    episode,
    enabled: wantStreams && canSwitchStream,
    loaded: url !== null,
    now,
    pickForRoom: room?.pickLanguage,
    heights: hls.qualities.map((q) => q.height),
    chooseAudio,
    chooseSubtitle,
    showSubtitle: subtitles.showTrack,
    position: () => video.current?.currentTime ?? current,
    reload: (href) => router.replace(href),
    asked: { source, lang, audio: props.audio, subs: subtitleLang },
    restart: (subs) => {
      subtitles.startOn(subs);
      retry();
    },
    onPicked: () => setSettingsOpen(false),
  });
  const roomLanguage = useRoomLanguage({
    room,
    asked: { source, lang },
    // `askStreams` is set by the metadata, when the stream's own tracks are in.
    loaded: url !== null && askStreams,
    now,
    choices: language.choices,
    failed: language.failed,
    chooseAudio: hls.chooseAudio,
    showSubtitle: subtitles.showTrack,
    startOn: subtitles.startOn,
    retry,
  });
  // The room's stream couldn't play for the host, or lacks the room's language: the room moves on.
  const following = useFollowFallback({
    room,
    animeId,
    episode,
    asked: { source, lang },
    playing: playingFrom,
    ready: url !== null,
    failed: error !== null,
    automatic,
    language: roomLanguage,
  });

  // Whole seconds, so the small corrections players make to the length don't ask again.
  const length = url && Number.isFinite(duration) && duration > 0 ? Math.round(duration) : 0;
  // Someone who turned the buttons off never asks AniSkip either.
  const skips = useSkips(ownSkips, animeId, episode, showSkips ? length : 0);
  const skip = showSkips ? activeSkip(skips, current) : undefined;
  const skipNow = useCallback(() => {
    const v = video.current;
    const target = showSkips ? activeSkip(skips, v?.currentTime ?? 0) : undefined;
    if (v && target) v.currentTime = target.end;
  }, [skips, showSkips]);

  const goNext = useCallback(() => {
    if (next === undefined) return;
    // In a room the next episode is a vote, and the room moves everyone together.
    if (room) void room.pickEpisode(next);
    else router.push(watchHref(nextSource, animeId, next, nextLang));
  }, [next, router, nextSource, animeId, nextLang, room]);

  useEffect(() => {
    if (countdown === null) return;
    if (countdown <= 0) {
      goNext();
      return;
    }
    const id = setTimeout(() => setCountdown((c) => (c === null ? null : c - 1)), 1000);
    return () => clearTimeout(id);
  }, [countdown, goNext]);

  // What the last press on the picture came from: a finger shows and hides the controls, a mouse
  // plays and pauses.
  const touched = useRef(false);
  const poke = useCallback(() => {
    setActive(true);
    clearTimeout(hideTimer.current);
    hideTimer.current = setTimeout(() => setActive(false), HIDE_CONTROLS_MS);
  }, []);

  useEffect(() => () => clearTimeout(hideTimer.current), []);

  const closeSettings = useCallback(() => setSettingsOpen(false), []);
  usePlayerKeys(
    { togglePlay, seekBy, changeVolume, toggleFullscreen, toggleMute, goNext, skipNow, closeSettings, poke },
    settingsOpen,
    !commentsOpen,
  );

  // Reading comments pauses the episode, and stops the countdown to the next one.
  const openComments = useCallback(() => {
    video.current?.pause();
    setCountdown(null);
    setSettingsOpen(false);
    setCommentsOpen(true);
  }, []);
  const closeComments = useCallback(() => setCommentsOpen(false), []);

  function switchStream(to: StreamChoice) {
    setSettingsOpen(false);
    if (sameStream(to, playingFrom) && !error) return;
    // What was asked for already: a fallback answered or it failed, so ask again.
    if (sameStream(to, { source, lang })) {
      retry();
      return;
    }
    // Best effort: the title opens from here next time.
    void api.PUT("/watch/choice/{anime_id}", { params: { path: { anime_id: animeId } }, body: to }).catch(() => undefined);
    // The room reloads everyone's player at the room's position.
    if (room?.switchStream) {
      void room.switchStream(to);
      return;
    }
    router.replace(watchHref(to.source, animeId, episode, to.lang, video.current?.currentTime ?? current));
  }

  async function startRoom() {
    const { data, error: body } = await api
      // A room plays the same stream for everyone, so it starts from what is playing now.
      .POST("/watch/rooms", { body: { source: answered, anime_id: animeId, title, episode, lang: answeredLang } })
      .catch(() => ({ data: undefined, error: { error: { code: "network" } } }));
    if (data) router.push(`/room/${data.code}`);
    else toast(t(errorKey(errorCode(body))), "error");
  }

  function onLoadedMetadata() {
    const v = video.current;
    if (!v) return;
    setDuration(v.duration);
    setAskStreams(true);
    sync.onLoadedMetadata();
    if (!started.current) {
      started.current = true;
      const from = attempt > 0 ? current : startAt;
      if (from > 0 && from < v.duration) v.currentTime = from;
    }
  }

  function onEnded(e: React.SyntheticEvent<HTMLVideoElement>) {
    setPlaying(false);
    setEnded(true);
    save(e.currentTarget);
    if (next !== undefined && autoNext) setCountdown(NEXT_COUNTDOWN);
  }

  // A guest whose video has one quality and no tracks has nothing to set.
  const hasSettings =
    !room || canSwitchStream || !url || !askStreams || tracks.length > 0 || audioNames.length > 1 || hls.qualities.length > 1;
  const others = canSwitchStream ? streams.filter((s) => !sameStream(s, { source, lang })) : [];
  const streamName = automatic ? t("autoPlaying", { stream: playingName }) : playingName;
  const shown = active || !playing || ended || settingsOpen || error !== null;
  const skipOffered = skip !== undefined && !error && !ended && !settingsOpen;

  // A room with its panel open: upright, the video is only a strip above it.
  const strip = room?.frame !== undefined;

  function onPictureClick() {
    if (!touched.current) return togglePlay();
    if (!shown) return poke();
    clearTimeout(hideTimer.current);
    setActive(false);
  }

  return (
    <div
      ref={stage}
      role="region"
      aria-label={t("region")}
      // Not onMouseMove: a tap sends one too, just before its click.
      onPointerMove={(e) => e.pointerType === "mouse" && poke()}
      // A finger on the controls keeps them up; while they are hidden, the tap itself shows them.
      onTouchStart={() => shown && poke()}
      className={`fixed z-[60] bg-black text-fg short:[--captions-clear:6.25rem] ${room?.frame ?? "inset-0"} ${shown ? "" : "cursor-none"}`}
    >
      <video
        ref={video}
        src={kind === "mp4" ? (url ?? undefined) : undefined}
        autoPlay={!room}
        playsInline
        x-webkit-airplay="allow"
        onPointerDown={(e) => {
          touched.current = e.pointerType === "touch";
        }}
        onClick={onPictureClick}
        onDoubleClick={toggleFullscreen}
        onLoadedMetadata={onLoadedMetadata}
        onDurationChange={() => video.current && setDuration(video.current.duration)}
        onTimeUpdate={(e) => {
          setCurrent(e.currentTarget.currentTime);
          onTime(e.currentTarget);
        }}
        onPlay={() => {
          setPlaying(true);
          setEnded(false);
          setCountdown(null);
          poke();
          sync.onPlay();
        }}
        onPause={(e) => {
          setPlaying(false);
          save(e.currentTarget);
          // The pause at the end of an episode is the video finishing, not someone pausing.
          if (!e.currentTarget.ended) sync.onPause();
        }}
        onSeeking={(e) => {
          // Moved back from the end: the episode is on again, paused, without its end card.
          if (!ended || e.currentTarget.ended) return;
          setEnded(false);
          setCountdown(null);
        }}
        onSeeked={sync.onSeeked}
        onEnded={onEnded}
        onWaiting={() => {
          setWaiting(true);
          sync.onWaiting();
        }}
        onCanPlay={() => {
          setWaiting(false);
          sync.onReady();
        }}
        onPlaying={() => {
          setWaiting(false);
          sync.onReady();
        }}
        onVolumeChange={() => {
          if (!video.current) return;
          setVolume(video.current.volume);
          setMuted(video.current.muted);
        }}
        // In a room the speed is the room's to nudge, never the viewer's to pick.
        onRateChange={() => !room && video.current && setRate(video.current.playbackRate)}
        onError={() => url && setError("playback_failed")}
        className="absolute inset-0 h-full w-full"
      >
        {tracks.map((track) => (
          <track key={track.url} kind="subtitles" src={`/api/proxy${track.url}`} srcLang={track.lang} label={track.label} />
        ))}
      </video>

      {/* Dims the picture behind the touch controls, but not the subtitles. */}
      {!error && !ended && (
        <div
          aria-hidden="true"
          className={`pointer-events-none absolute inset-0 hidden bg-black/30 transition-opacity duration-300 ${strip ? "pointer-coarse:landscape:block" : "pointer-coarse:block"} ${shown ? "opacity-100" : "opacity-0"}`}
        />
      )}

      {styled && <AssSubtitles key={styled} video={video} url={`/api/proxy${styled}`} fonts={fonts} onFail={subtitles.onAssFail} />}

      <SubtitleOverlay
        video={video}
        draw={!styled}
        selected={selected}
        tracksKey={tracks.map((track) => track.url).join()}
        style={style}
        controlsShown={shown && !error}
        controlsHeight={skipOffered ? SKIP_CAPTIONS.controls : CAPTIONS_CLEAR}
        restingHeight={skipOffered ? SKIP_CAPTIONS.resting : undefined}
      />

      {error && (
        <ErrorPanel error={error} film={film} backHref={backHref} onRetry={retry} others={others} names={names} onSwitch={switchStream} />
      )}

      <div
        className={`pointer-events-none absolute inset-0 flex flex-col justify-between pl-[env(safe-area-inset-left)] pr-[env(safe-area-inset-right)] pt-[env(safe-area-inset-top)] transition-opacity duration-300 ${shown ? "opacity-100" : "opacity-0 pointer-coarse:**:pointer-events-none!"}`}
      >
        {!error && !ended && !sync.blocked && (
          <CenterControls strip={strip} playing={playing} waiting={waiting} onTogglePlay={togglePlay} onSeekBy={seekBy} />
        )}
        <div className={`${fade} top-0 h-[calc(7rem+env(safe-area-inset-top))] bg-gradient-to-b [@media(min-height:32rem)]:h-[calc(10rem+env(safe-area-inset-top))]`} />
        <div className="pointer-events-auto relative flex items-center gap-3 px-4 pt-4 sm:px-8">
          <Link href={backHref} aria-label={t("back")} className={iconButton}>
            <PlayerIcon name="back" />
          </Link>
          <h1 className="min-w-0">
            <span className="block truncate text-xl leading-tight">{title}</span>
            <span className="block truncate font-sans text-sm tracking-normal text-soft">
              {!film && t("episode", { episode })}
              {!automatic && answered !== source && (
                <span className="ml-2">· {t("fallbackSource", { source: playingName })}</span>
              )}
            </span>
          </h1>
          {room ? (
            room.topBar
          ) : (
            <button
              type="button"
              onClick={() => void startRoom()}
              aria-label={t("watchTogether")}
              className="press ml-auto flex h-11 min-w-11 shrink-0 items-center justify-center gap-2 rounded-full text-fg hover:bg-white/10 sm:border sm:border-white/25 sm:px-4"
            >
              <PlayerIcon name="people" />
              <span className="whitespace-nowrap text-sm font-bold max-sm:hidden">{t("watchTogether")}</span>
            </button>
          )}
        </div>

        {!error && (
          <ControlBar
            current={current}
            duration={duration}
            playing={playing}
            muted={muted}
            volume={volume}
            fullscreen={fullscreen}
            settingsOpen={settingsOpen}
            hasSettings={hasSettings}
            strip={strip}
            ended={ended}
            hasNext={next !== undefined}
            airPlay={hls.airPlay}
            onSeekTo={(seconds) => {
              if (video.current) video.current.currentTime = seconds;
              setCurrent(seconds);
              // A long drag keeps the controls up.
              poke();
            }}
            onTogglePlay={togglePlay}
            onSeekBy={seekBy}
            onToggleMute={toggleMute}
            onVolume={(level) => {
              const v = video.current;
              if (!v) return;
              v.volume = level;
              v.muted = v.volume === 0;
            }}
            onToggleSettings={() => {
              setSettingsView("main");
              setSettingsOpen((o) => !o);
            }}
            language={
              language.listed
                ? {
                    label: language.label,
                    onOpen: () => {
                      setSettingsView("language");
                      setSettingsOpen(true);
                    },
                  }
                : null
            }
            comments={
              commentScope
                ? { open: commentsOpen, fresh: (commentSummary?.total ?? 0) > 0, onToggle: () => (commentsOpen ? closeComments() : openComments()) }
                : null
            }
            onNext={goNext}
            onToggleFullscreen={toggleFullscreen}
          />
        )}
      </div>

      {/* Above the controls and shifted with them (see CenterControls), so on touch screens it
          turns inside the play button. */}
      {!error && waiting && (
        <div className="pointer-events-none absolute inset-0 flex items-center justify-center short:pb-10" role="status">
          <span className="h-12 w-12 animate-spin rounded-full border-4 border-white/20 border-t-accent" />
          <span className="sr-only">{t(film ? "loadingFilm" : "loading")}</span>
        </div>
      )}

      {room?.overlay}
      {room && (
        <RoomNotices
          blocked={sync.blocked}
          onUnblock={sync.unblock}
          controlsShown={shown}
          otherSource={
            url && !automatic && !following && !sameStream(playingFrom, { source, lang })
              ? {
                  room: streamLabel(names, { source, lang }),
                  onMove: room.switchStream ? () => void room.switchStream?.(playingFrom) : undefined,
                }
              : undefined
          }
          moved={
            roomLanguage.unavailable && canSwitchStream && room?.language
              ? t("roomLanguageMissing", { language: spoken(room.language) })
              : moved
                ? t(moved.why === "language" ? "roomFollowedLanguage" : "roomFollowedFallback", moveLabels(names, moved.from, moved.to))
                : undefined
          }
          debug={room.debug && { stats: sync.stats, ...room.debug }}
        />
      )}

      {settingsOpen && !error && (
        <>
          <button
            type="button"
            tabIndex={-1}
            aria-hidden="true"
            onClick={closeSettings}
            className="absolute inset-0 cursor-default"
          />
          <SettingsMenu
            key={settingsView}
            languages={language.listed ? language.rows() : null}
            languageName={language.label}
            forRoom={room !== undefined}
            initialView={settingsView}
            qualities={hls.qualities}
            quality={hls.quality}
            onQuality={hls.chooseQuality}
            audioTracks={audioNames}
            audioTrack={hls.audioTrack}
            onAudioTrack={chooseAudio}
            streams={canSwitchStream ? streams.map((s) => streamLabel(names, s)) : []}
            stream={streams.findIndex((s) => sameStream(s, picked))}
            onStream={(index) => switchStream(streams[index])}
            streamName={streamName}
            subtitleNames={subtitleNames}
            subtitle={selected}
            onSubtitle={chooseSubtitle}
            speeds={room ? [] : SPEEDS}
            rate={rate}
            onRate={(r) => {
              if (video.current) video.current.playbackRate = r;
            }}
            style={style}
            onStyle={subtitles.changeStyle}
            onClose={closeSettings}
          />
        </>
      )}

      {skip && skipOffered && (
        <div
          style={{ bottom: SKIP_REST }}
          className={`absolute right-[max(1rem,env(safe-area-inset-right))] transition-transform duration-300 motion-reduce:transition-none sm:right-[max(2rem,env(safe-area-inset-right))] ${shown ? "-translate-y-[5.5rem]" : ""}`}
        >
          <button
            type="button"
            onClick={skipNow}
            className="press min-h-11 rounded-full border border-white/40 bg-black/70 px-5 py-2.5 text-sm font-bold text-fg hover:bg-black/90"
          >
            {t(skip.kind === "intro" ? "skipIntro" : skip.kind === "recap" ? "skipRecap" : "skipOutro")}
          </button>
        </div>
      )}

      {language.notice && !error && (
        <div
          role="status"
          className="pointer-events-none absolute left-1/2 top-[calc(5rem+env(safe-area-inset-top))] flex w-max max-w-[calc(100%-2rem)] -translate-x-1/2 items-center gap-2.5 rounded-2xl border border-line bg-surface px-4 py-2.5 text-sm text-fg"
        >
          {language.notice.busy && (
            <span aria-hidden="true" className="h-4 w-4 shrink-0 animate-spin rounded-full border-2 border-line-strong border-t-accent motion-reduce:animate-none" />
          )}
          <span>{language.notice.text}</span>
        </div>
      )}

      {dropped.asking && !error && <DroppedPrompt onAccept={dropped.accept} onDismiss={dropped.dismiss} />}

      {ended && !error && (
        <EndCard
          next={next}
          film={film}
          countdown={countdown}
          autoNext={autoNext}
          backHref={backHref}
          onPlayNext={goNext}
          onCancelCountdown={() => setCountdown(null)}
          strip={strip}
          comments={commentSummary ? { summary: commentSummary, part: film ? tc("film") : tc("episode", { n: episode }), onOpen: openComments } : null}
        />
      )}

      {commentsOpen && commentScope && <CommentsPanel scope={commentScope} title={title} onClose={closeComments} />}
    </div>
  );
}
