// HxLayout.tsx -- hermes-ui.css layout primitives as MUI components (shell, page, header, section, surface,
// row list, key/value, split, stat tiles, pinned phone bar). Each renders a data-hx* hook that ui_lint.js reads
// (data-hx="page|page-header|section|actions|surface|nav|split", data-hx-rows, data-hx-kv), so the spacing and
// consistency rules judge MUI pages exactly like Web Awesome pages. Vendor this file next to the theme files.
import { useMemo, type ReactNode } from "react";
import { CacheProvider } from "@emotion/react";
import { BottomNavigation, BottomNavigationAction, Box, CssBaseline, ListItemButton, ListItemIcon, Paper, Toolbar, AppBar,
  Typography, type SxProps, type Theme } from "@mui/material";
import { ThemeProvider } from "@mui/material/styles";
import { createHermesTheme } from "./createHermesTheme";
import { createHermesEmotionCache } from "./emotionCache";
import { useHxPrefs } from "./prefs";

/** Emotion cache with the CSP nonce + Hermes theme from the Display prefs + CssBaseline (publishes --hx-* vars). */
export function HxProvider({ children, nonceMeta = "hx-nonce" }: { children: ReactNode; nonceMeta?: string }) {
  const cache = useMemo(() => createHermesEmotionCache(nonceMeta), [nonceMeta]);
  const p = useHxPrefs();
  const theme = useMemo(() => createHermesTheme({ mode: p.mode, accent: p.accent, density: p.density }), [p.mode, p.accent, p.density]);
  return <CacheProvider value={cache}><ThemeProvider theme={theme}><CssBaseline />{children}</ThemeProvider></CacheProvider>;
}

export interface HxNavItem { label: string; href: string; icon: ReactNode; current?: boolean; extra?: boolean; group?: string }

/** App bar + nav: left sidebar >= 900px, bottom tab bar below (max 5 items; `extra` items only in the sidebar). */
export function AppShell({ brand, title, actions, nav, children }: { brand?: ReactNode; title: string; actions?: ReactNode; nav: HxNavItem[]; children: ReactNode }) {
  const tabs = nav.filter((n) => !n.extra).slice(0, 5);
  return (
    <Box sx={(t) => ({ display: "grid", minHeight: "100dvh", gridTemplate: `"bar" auto "main" 1fr / minmax(0, 1fr)`,
      [t.hx.wide]: { gridTemplate: `"bar bar" auto "nav main" 1fr / ${220}px minmax(0, 1fr)` } })}>
      <AppBar sx={{ gridArea: "bar", pt: "env(safe-area-inset-top)" }}>
        <Toolbar disableGutters>
          {brand}
          <Typography component="span" sx={(t) => ({ fontSize: t.hx.d.font.l, fontWeight: 600, whiteSpace: "nowrap" })}>{title}</Typography>
          <Box sx={{ flex: 1 }} />
          {actions}
        </Toolbar>
      </AppBar>
      <Box component="nav" aria-label="Main" data-hx="nav" sx={(t) => ({ display: "none", [t.hx.wide]: {
        display: "flex", gridArea: "nav", flexDirection: "column", gap: "2px", position: "sticky", alignSelf: "start",
        top: t.hx.d.appbar, height: `calc(100dvh - ${t.hx.d.appbar}px)`, overflowY: "auto",
        p: `${t.hx.d.space.s}px ${t.hx.d.space.xs}px`, bgcolor: t.hx.r.surface, borderRight: `1px solid ${t.hx.r.border}` } })}>
        {nav.map((n, i) => (
          <Box key={n.href + i} sx={{ display: "contents" }}>
            {n.group && <Typography component="span" sx={(t) => ({ p: `${t.hx.d.space.s}px ${t.hx.d.space.s}px ${t.hx.d.space["2xs"]}px`, fontSize: t.hx.d.font.xs, color: t.hx.r.quiet, fontWeight: 600 })}>{n.group}</Typography>}
            <ListItemButton component="a" href={n.href} selected={!!n.current} aria-current={n.current ? "page" : undefined}
              sx={(t) => ({ flex: "none", gap: `${t.hx.d.space.xs}px`, minHeight: t.hx.d.navItem, px: `${t.hx.d.space.s}px`, py: 0, fontSize: t.hx.d.font.s, fontWeight: 500,
                [t.hx.coarse]: { minHeight: t.hx.touch }, "& svg": { fontSize: "1.1em" } })}>
              <ListItemIcon>{n.icon}</ListItemIcon><span>{n.label}</span>
            </ListItemButton>
          </Box>
        ))}
      </Box>
      <Box component="main" sx={(t) => ({ gridArea: "main", minWidth: 0, pb: "calc(56px + env(safe-area-inset-bottom))", [t.hx.wide]: { pb: 0 } })}>{children}</Box>
      <Paper component="nav" aria-label="Main" square variant="elevation" elevation={0} sx={(t) => ({ position: "fixed", inset: "auto 0 0 0", zIndex: 20, pb: "env(safe-area-inset-bottom)", [t.hx.wide]: { display: "none" } })}>
        <BottomNavigation showLabels value={tabs.findIndex((n) => n.current)}>
          {tabs.map((n) => <BottomNavigationAction key={n.href} label={n.label} icon={n.icon} href={n.href} component="a" aria-current={n.current ? "page" : undefined} />)}
        </BottomNavigation>
      </Paper>
    </Box>
  );
}

export function Page({ narrow, children }: { narrow?: boolean; children: ReactNode }) {
  return <Box data-hx="page" sx={(t) => ({ maxWidth: narrow ? 760 : 1280, mx: "auto", p: `${t.hx.d.gutter}px`, display: "flex", flexDirection: "column", gap: `${t.hx.d.gutter}px` })}>{children}</Box>;
}

/** Title and actions share the first row (vertically centred); meta beside the title, below it on phones. */
export function PageHeader({ title, meta, actions }: { title: ReactNode; meta?: ReactNode; actions?: ReactNode }) {
  return (
    <Box data-hx="page-header" sx={(t) => ({ display: "grid", alignItems: "center", gap: `${t.hx.d.space["2xs"]}px ${t.hx.d.space.m}px`,
      gridTemplateColumns: "auto minmax(0, 1fr) auto", gridTemplateAreas: `"title meta actions"`,
      [t.hx.phone]: { gridTemplateColumns: "minmax(0, 1fr) auto", gridTemplateAreas: `"title actions" "meta meta"` } })}>
      <Typography variant="h1" sx={{ gridArea: "title" }}>{title}</Typography>
      {meta && <Box data-hx="meta" sx={(t) => ({ gridArea: "meta", color: t.hx.r.quiet, fontSize: t.hx.d.font.s, minWidth: 0 })}>{meta}</Box>}
      {actions && <Actions sx={{ gridArea: "actions" }}>{actions}</Actions>}
    </Box>
  );
}

export function Actions({ children, sx }: { children: ReactNode; sx?: SxProps<Theme> }) {
  return <Box data-hx="actions" sx={[(t) => ({ display: "flex", alignItems: "center", justifyContent: "flex-end", gap: `${t.hx.d.space.xs}px`, minWidth: 0 }), ...(Array.isArray(sx) ? sx : [sx])]}>{children}</Box>;
}

export function Section({ title, count, actions, children, id }: { title: ReactNode; count?: ReactNode; actions?: ReactNode; children: ReactNode; id?: string }) {
  return (
    <Box component="section" data-hx="section" id={id} sx={(t) => ({ display: "flex", flexDirection: "column", gap: `${t.hx.d.space.s}px` })}>
      <Box component="header" sx={(t) => ({ display: "flex", alignItems: "center", gap: `${t.hx.d.space.xs}px`, minHeight: t.hx.d.control })}>
        <Typography variant="h2" sx={{ flex: "none" }}>{title}</Typography>
        {count != null && <Box component="span" sx={(t) => ({ flex: "none", color: t.hx.r.quiet, fontSize: t.hx.d.font.s })}>{count}</Box>}
        {actions && <Actions sx={{ flex: "0 1 auto", ml: "auto" }}>{actions}</Actions>}
      </Box>
      {children}
    </Box>
  );
}

/** Flat bordered surface; `pad` = the hx-surface--pad inset (space-m block, inset-x inline). */
export function Surface({ pad, children, sx }: { pad?: boolean; children: ReactNode; sx?: SxProps<Theme> }) {
  return <Paper variant="outlined" data-hx="surface" sx={[(t) => (pad ? { p: `${t.hx.d.space.m}px ${t.hx.d.insetX}px` } : {}), ...(Array.isArray(sx) ? sx : [sx])]}>{children}</Paper>;
}

/** Dense row list (.hx-list): every row one height; a list holding buttons sizes all rows to the control row. */
export function RowList({ children, label }: { children: ReactNode; label?: string }) {
  return (
    <Box component="ul" data-hx-rows aria-label={label} sx={(t) => ({ listStyle: "none", m: 0, p: 0, bgcolor: t.hx.r.surface, border: `1px solid ${t.hx.r.border}`, borderRadius: `${t.hx.radius}px`,
      "& > li": { minHeight: t.hx.d.row }, "&:has(.MuiButton-root) > li": { minHeight: t.hx.d.listRowWithControls, [t.hx.coarse]: { minHeight: t.hx.touch + 2 * t.hx.d.insetY + 1 } } })}>{children}</Box>
  );
}

export function Row({ lead, primary, href, meta, trail }: { lead?: ReactNode; primary: ReactNode; href?: string; meta?: ReactNode; trail?: ReactNode }) {
  return (
    <Box component="li" sx={(t) => ({ display: "flex", flexWrap: "wrap", alignItems: "center", gap: `${t.hx.d.space.xs}px ${t.hx.d.space.s}px`, m: 0, position: "relative",
      p: `${t.hx.d.insetY}px ${t.hx.d.insetX}px`, borderBottom: `1px solid ${t.hx.r.border}`, "&:last-child": { borderBottom: 0 }, "&:hover": { bgcolor: t.hx.r.hover },
      [t.hx.phone]: { alignItems: "flex-start" } })}>
      {lead && <Box component="span" sx={(t) => ({ flex: "none", width: "1.25em", justifyContent: "center", color: t.hx.r.quiet, display: "flex", "& svg": { fontSize: "1.15em" }, [t.hx.phone]: { height: "1.6em", alignItems: "center" } })}>{lead}</Box>}
      <Box component="span" sx={(t) => ({ flex: "1 1 16rem", minWidth: 0, display: "flex", alignItems: "baseline", gap: `${t.hx.d.space.xs}px`, flexWrap: "wrap",
        [t.hx.phone]: { flex: "1 1 0", flexDirection: "column", alignItems: "flex-start", gap: 0 } })}>
        {href ? <Box component="a" href={href} data-hx-primary sx={{ color: "inherit", textDecoration: "none", fontWeight: 500, "&::after": { content: '""', position: "absolute", inset: 0 } }}>{primary}</Box>
              : <Box component="span" sx={{ fontWeight: 500 }}>{primary}</Box>}
        {meta && <Box component="span" sx={(t) => ({ color: t.hx.r.quiet, fontSize: t.hx.d.font.s })}>{meta}</Box>}
      </Box>
      {trail && <Box component="span" sx={(t) => ({ flex: "none", ml: "auto", display: "flex", alignItems: "center", gap: `${t.hx.d.space.xs}px`, "& > *": { position: "relative", zIndex: 1 },
        [t.hx.phone]: { flex: "1 0 100%", justifyContent: "flex-end" } })}>{trail}</Box>}
    </Box>
  );
}

/** Key/value details (dl.hx-kv): one label column, values start at one x. */
export function KeyValue({ items }: { items: [ReactNode, ReactNode][] }) {
  return (
    <Box component="dl" data-hx-kv sx={(t) => ({ display: "grid", gridTemplateColumns: "max-content 1fr", gap: `${t.hx.d.space["2xs"]}px ${t.hx.d.space.m}px`, m: 0,
      "& dt": { color: t.hx.r.quiet, fontSize: t.hx.d.font.s }, "& dd": { m: 0, minWidth: 0, overflowWrap: "anywhere" } })}>
      {items.map(([k, v], i) => <Box key={i} sx={{ display: "contents" }}><dt>{k}</dt><dd>{v}</dd></Box>)}
    </Box>
  );
}

/** Details page: main 2/3 + aside 1/3 at >= 1100px, one column (aside after main) below. */
export function Split({ main, aside }: { main: ReactNode; aside: ReactNode }) {
  const col = (t: Theme) => ({ display: "flex", flexDirection: "column" as const, gap: `${t.hx.d.gutter}px`, minWidth: 0 });
  return (
    <Box data-hx="split" sx={(t) => ({ display: "grid", gap: `${t.hx.d.gutter}px`, gridTemplateColumns: "minmax(0, 1fr)", alignItems: "start", [t.hx.split]: { gridTemplateColumns: "minmax(0, 2fr) minmax(16rem, 1fr)" } })}>
      <Box sx={col}>{main}</Box><Box component="aside" sx={col}>{aside}</Box>
    </Box>
  );
}

export function StatGrid({ children }: { children: ReactNode }) {
  return <Box sx={(t) => ({ display: "grid", gap: `${t.hx.d.space.xs}px`, gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 104px), 1fr))" })}>{children}</Box>;
}

/** hx-stat: label + big number, tone stripe on the leading edge; content starts at the shared inset. */
export function Stat({ label, value, tone = "neutral" }: { label: string; value: ReactNode; tone?: "brand" | "success" | "warning" | "danger" | "neutral" }) {
  return (
    <Box data-hx="surface" sx={(t) => {
      const c = { brand: t.hx.a.solid, success: t.hx.status.success.solid, warning: t.hx.status.warning.solid, danger: t.hx.status.danger.solid, neutral: t.hx.r.borderStrong }[tone];
      return { display: "flex", flexDirection: "column", gap: `${t.hx.d.space["2xs"]}px`, bgcolor: t.hx.r.surface, border: `1px solid ${t.hx.r.border}`, borderInlineStart: `3px solid ${c}`,
        borderRadius: `${t.hx.radius}px`, p: `${t.hx.d.space.s}px ${t.hx.d.insetX}px ${t.hx.d.space.s}px ${t.hx.d.insetX - 2}px` };
    }}>
      <Box component="span" sx={(t) => ({ color: t.hx.r.quiet, fontSize: t.hx.d.font.s })}>{label}</Box>
      <Box component="span" sx={(t) => ({ fontSize: t.hx.d.font.xxl, fontWeight: 600, fontVariantNumeric: "tabular-nums", lineHeight: 1.1 })}>{value}</Box>
    </Box>
  );
}

/** Phone-only decision bar, pinned above the bottom tab bar. Place it LAST in the page: sticky keeps it on screen
 *  while content scrolls underneath, and at the end of the page it rests in its own slot, so nothing stays hidden
 *  under it. Same horizontal inset as the cards (it lives inside Page), opaque raised background, equal padding. */
export function PinnedBar({ children }: { children: ReactNode }) {
  return (
    <Box data-hx="pinned-bar" sx={(t) => ({ display: "none", [t.hx.phone]: {
      display: "flex", gap: `${t.hx.d.space.xs}px`, justifyContent: "flex-end", alignItems: "center", position: "sticky", zIndex: 10,
      bottom: `calc(56px + env(safe-area-inset-bottom) + ${t.hx.d.space.xs}px)`, p: `${t.hx.d.insetX}px`,
      bgcolor: t.hx.r.raised, border: `1px solid ${t.hx.r.border}`, borderRadius: `${t.hx.radius}px`, boxShadow: t.hx.r.elev[1] } })}>{children}</Box>
  );
}
