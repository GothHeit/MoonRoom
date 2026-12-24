import { API_URL } from "./config";

/** Whether the API can send password recovery email. Any failure counts as off, so the pages stay usable. */
export async function emailRecoveryOn(): Promise<boolean> {
  try {
    const res = await fetch(`${API_URL}/auth/features`, { cache: "no-store", signal: AbortSignal.timeout(2000) });
    if (!res.ok) return false;
    return ((await res.json()) as { email_recovery?: boolean }).email_recovery === true;
  } catch {
    return false;
  }
}
