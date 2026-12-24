"use client";

import { useEffect, useRef, useState } from "react";

import { avatarSrc, initialHue, type AvatarInfo } from "@/lib/avatar";

type Props = {
  userId: string;
  username: string;
  avatar: AvatarInfo;
  /** Side length in pixels. */
  size?: number;
  className?: string;
};

/**
 * The user's picture, or their initial on a colour of their own when they have none or the
 * picture cannot be loaded (refused, gone, offline): a broken image is never shown.
 */
export function Avatar({ userId, username, avatar, size = 32, className = "" }: Props) {
  const src = avatarSrc(userId, avatar);
  const style = { width: size, height: size };
  const [failed, setFailed] = useState<string | null>(null);
  const img = useRef<HTMLImageElement>(null);

  // The error can fire before React is listening (server-rendered page): look again once mounted.
  useEffect(() => {
    const el = img.current;
    if (src && el && el.complete && el.naturalWidth === 0) setFailed(src);
  }, [src]);

  if (src && failed !== src) {
    // eslint-disable-next-line @next/next/no-img-element -- tiny user-provided image, already sized
    return (
      <img
        ref={img}
        src={src}
        alt=""
        width={size}
        height={size}
        style={style}
        className={`shrink-0 rounded-full object-cover ${className}`}
        referrerPolicy="no-referrer"
        onError={() => setFailed(src)}
      />
    );
  }
  return (
    <span
      aria-hidden="true"
      style={{ ...style, backgroundColor: `hsl(${initialHue(username)} 45% 32%)`, fontSize: size * 0.45 }}
      className={`flex shrink-0 items-center justify-center rounded-full font-bold uppercase ${className}`}
    >
      {username.charAt(0)}
    </span>
  );
}
