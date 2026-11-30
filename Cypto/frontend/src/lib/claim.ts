/**
 * Claim-invitation tokens.
 *
 * The emailed link is `/claim#t=<token>`. The token sits in the URL fragment, which
 * browsers never send to servers, so it stays out of access logs and Referer headers.
 * The page moves it into sessionStorage (so it survives a trip through login or
 * registration) and removes it from the address bar immediately.
 */

const STORAGE_KEY = "proofpass.pending-claim";
export const TOKEN_PATTERN = /^[A-Za-z0-9_-]{16,64}$/;

/** Accepts "#t=...", a full claim link, or a bare token; returns null for anything else. */
export function extractToken(input: string): string | null {
  const trimmed = input.trim();
  const fragment = trimmed.match(/#t=([A-Za-z0-9_-]+)\s*$/);
  const candidate = fragment ? fragment[1] : trimmed;
  return TOKEN_PATTERN.test(candidate) ? candidate : null;
}

export function stashToken(token: string): void {
  try {
    sessionStorage.setItem(STORAGE_KEY, token);
  } catch {
    /* storage unavailable (private mode): the user can reopen the emailed link */
  }
}

export function readStashedToken(): string | null {
  try {
    const value = sessionStorage.getItem(STORAGE_KEY);
    return value && TOKEN_PATTERN.test(value) ? value : null;
  } catch {
    return null;
  }
}

export function clearStashedToken(): void {
  try {
    sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    /* ignore */
  }
}

/**
 * Reads the token from the URL fragment (preferred) or sessionStorage, stores it, and
 * strips the fragment from the address bar. Call once when the claim page mounts.
 */
export function captureToken(
  location: { hash: string; pathname: string; search: string },
  history: { replaceState(data: unknown, unused: string, url?: string | null): void },
): string | null {
  const fromUrl = location.hash ? extractToken(location.hash) : null;
  if (fromUrl) {
    stashToken(fromUrl);
    history.replaceState(null, "", location.pathname + location.search);
    return fromUrl;
  }
  return readStashedToken();
}
