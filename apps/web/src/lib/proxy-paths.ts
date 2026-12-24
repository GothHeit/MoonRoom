// The API paths the browser may reach through /api/proxy. Everything else (above all /auth/*,
// which the web server calls itself so it can manage the cookies) is refused.
const PREFIXES = ["anime", "manga", "home", "invites", "watch", "me", "friends", "comments", "notifications", "push", "chats"];

// Dot segments and anything that could be read as a path separator are never legitimate.
const unsafeSegment = (segment: string) => segment.startsWith("..") || segment === "." || /[/\\]/.test(segment);

export function isProxyPathAllowed(path: string[]): boolean {
  const [first, second] = path;
  // The TV player's reports (see usePlaybackReports).
  if (first === "tv") return path.length === 2 && second === "playback";
  if (first === "mal") return path.length === 2 && second === "link";
  // A signed-in phone approving a TV's code. Starting and polling a code go through
  // /api/auth/device, which keeps the TV's secret in a cookie.
  if (first === "auth") {
    // The TV PIN: its status, entering and locking again on the TV, setting and removing it in Settings (on a phone, or on the TV itself).
    if (second === "pin") {
      if (path.length === 2) return true;
      if (path.length === 3) return ["unlock", "lock", "remove", "tv"].includes(path[2]);
      return path.length === 4 && path[2] === "tv" && path[3] === "remove";
    }
    return path.length === 3 && second === "device" && ["lookup", "approve", "deny"].includes(path[2]);
  }
  if (first === "admin") {
    // The owner's member list and one-time password reset links; the API checks admin rights.
    if (path.some(unsafeSegment)) return false;
    if (path.length === 2) return second === "users";
    return path.length === 4 && second === "users" && path[3] === "password-reset";
  }
  if (first === "users") {
    const clean = !path.some(unsafeSegment);
    // /users/lookup, /users/{id}/avatar and /users/{id}/profile
    return clean && ((path.length === 2 && second === "lookup") || (path.length === 3 && (path[2] === "avatar" || path[2] === "profile")));
  }
  return PREFIXES.includes(first) && !path.some(unsafeSegment);
}

/** Error codes that mean "the access token is bad", the only 401s a refresh can fix. */
const AUTH_CODES = ["not_authenticated", "invalid_token"];

export async function isAuthFailure(response: Response): Promise<boolean> {
  if (response.status !== 401) return false;
  try {
    const body = (await response.clone().json()) as { error?: { code?: string } };
    return AUTH_CODES.includes(body.error?.code ?? "");
  } catch {
    return false;
  }
}
