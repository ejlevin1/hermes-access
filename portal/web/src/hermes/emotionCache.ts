// emotionCache.ts -- Emotion cache for a strict CSP: style-src 'self' 'nonce-N' (never 'unsafe-inline').
// The server puts a fresh nonce in BOTH the CSP header and <meta name="hx-nonce" content="N"> on every response
// (kanban-tasks: name "kt-nonce"). Emotion stamps it on every <style> it creates, including the ones for MUI
// Portals (Dialog, Menu, Popover, Tooltip), because they all share this one cache. Use exactly ONE cache:
// a second Emotion instance (a library bundling its own @emotion/react) has no nonce and its styles are blocked.
import createCache, { type EmotionCache } from "@emotion/cache";

export function readNonce(metaName = "hx-nonce"): string | undefined {
  const v = document.querySelector<HTMLMetaElement>(`meta[name="${metaName}"]`)?.content;
  return v && !v.startsWith("__") ? v : undefined;   // an unreplaced placeholder means "no nonce" (dev server)
}

export function createHermesEmotionCache(metaName = "hx-nonce"): EmotionCache {
  const nonce = readNonce(metaName);
  if (!nonce) console.warn(`hx: no <meta name="${metaName}"> nonce; MUI styles will be blocked under a strict CSP`);
  // prepend: MUI's styles go first in <head>, so the app's own stylesheet (if any) wins at equal specificity.
  return createCache({ key: "hx", nonce, prepend: true });
}
