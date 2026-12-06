// prefs.ts -- Display preferences for React + MUI apps, compatible with assets/hermes-boot.js:
// same localStorage keys (hx.theme, hx.density, hx.accent), same values and defaults, same one-view URL overrides
// (?theme=&density=&accent=), same <html> marks (wa-light|wa-dark class, data-density, data-accent) and the same
// 'hx-prefs' event, so a choice made in a Web Awesome app carries into an MUI app and back (same origin).
// If hermes-boot.js is also on the page (a mixed legacy/React document), writes go through its window.hx.set so
// there is one writer, and its 'hx-prefs' events re-render React.
import { useSyncExternalStore } from "react";
import { hxTokens, type HxAccent, type HxDensity, type HxMode } from "./hermes-mui-theme";

export type HxTheme = HxMode | "system";
export interface HxPrefs { theme: HxTheme; density: HxDensity; accent: HxAccent }
type Key = keyof HxPrefs;

export const HX_OPTIONS: { [K in Key]: readonly HxPrefs[K][] } = {
  theme: ["light", "dark", "system"],
  density: hxTokens.densities,
  accent: hxTokens.accents,
};
const DEFAULTS: HxPrefs = { theme: "system", density: hxTokens.defaultDensity, accent: hxTokens.defaultAccent };
const qs = new URLSearchParams(location.search);
const mq = typeof matchMedia === "function" ? matchMedia("(prefers-color-scheme: dark)") : null;
const listeners = new Set<() => void>();

function valid<K extends Key>(k: K, v: unknown): v is HxPrefs[K] {
  return (HX_OPTIONS[k] as readonly unknown[]).includes(v);
}
function read<K extends Key>(k: K): HxPrefs[K] {
  let v: unknown = qs.get(k);
  if (!valid(k, v)) { try { v = localStorage.getItem("hx." + k); } catch { v = null; } }
  return valid(k, v) ? v : DEFAULTS[k];
}

let snapshot: HxPrefs & { mode: HxMode } = compute();
function compute() {
  const p = { theme: read("theme"), density: read("density"), accent: read("accent") };
  const mode: HxMode = p.theme === "dark" || (p.theme === "system" && !!mq?.matches) ? "dark" : "light";
  return { ...p, mode };
}
function apply() {
  snapshot = compute();
  const de = document.documentElement;
  de.classList.toggle("wa-dark", snapshot.mode === "dark");
  de.classList.toggle("wa-light", snapshot.mode === "light");
  de.setAttribute("data-density", snapshot.density);
  de.setAttribute("data-accent", snapshot.accent);
  document.dispatchEvent(new CustomEvent("hx-prefs", { detail: { theme: snapshot.theme, density: snapshot.density, accent: snapshot.accent } }));
  listeners.forEach((fn) => fn());
}

export function getPrefs() { return snapshot; }
export function setPref<K extends Key>(k: K, v: HxPrefs[K]): void {
  if (!valid(k, v)) throw new Error(`setPref: bad ${k}=${String(v)}`);
  qs.delete(k);   // an explicit choice beats the one-view URL override, like hermes-boot.js
  if (window.hx && !SHIM.has(window.hx)) { window.hx.set(k, v); return; }   // boot stores, applies, fires hx-prefs
  try { localStorage.setItem("hx." + k, v); } catch { /* private mode: this view only */ }
  apply();
}
function subscribe(fn: () => void) { listeners.add(fn); return () => { listeners.delete(fn); }; }

/** Current prefs + the resolved light/dark mode; re-renders on change (this tab, other tabs, OS theme). */
export function useHxPrefs() { return useSyncExternalStore(subscribe, getPrefs, getPrefs); }

function refresh() { snapshot = compute(); listeners.forEach((fn) => fn()); }   // re-read only; never re-dispatch
mq?.addEventListener?.("change", apply);
addEventListener("storage", (e) => { if (!e.key || e.key.startsWith("hx.")) apply(); });
document.addEventListener("hx-prefs", refresh);   // hermes-boot.js (or another bundle) changed something
apply();

// Console/QA parity with hermes-boot.js: hx.get('density'), hx.set('density', 'regular').
declare global { interface Window { hx?: { get: (k: Key) => string; set: (k: Key, v: string) => void; options: typeof HX_OPTIONS } } }
const SHIM = new WeakSet<object>();
if (!window.hx) { window.hx = { get: (k) => read(k), set: (k, v) => setPref(k, v as never), options: HX_OPTIONS }; SHIM.add(window.hx); }
