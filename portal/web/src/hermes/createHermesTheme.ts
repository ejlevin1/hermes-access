// createHermesTheme.ts -- MUI theme for Hermes React apps, built from the generated token data.
// House rules encoded here (same as hermes-theme.css + hermes-ui.css): one control height per density for EVERY
// button/input/select/toggle (size props have no effect), 44px on coarse pointers, list/table rows from the density
// tokens, flat in-flow surfaces (border, no shadow) and elevation only for floating layers, one corner radius,
// status chips = soft fill + on-soft text, focus ring 2px accent-8 offset 2px, no ripples.
// It also publishes the active roles as --hx-* CSS variables on :root so third-party widgets with plain CSS files
// (SVAR Gantt, React Flow) are themed from the same tokens (see references/react-mui.md).
import { createElement } from "react";
import { alpha, createTheme, type Theme } from "@mui/material/styles";
import ExpandMore from "@mui/icons-material/ExpandMore";
import NavigateNext from "@mui/icons-material/NavigateNext";
import { hxTokens, type HxAccent, type HxDensity, type HxDensityMetrics, type HxMode, type HxModeRoles, type HxTone } from "./hermes-mui-theme";

export interface HxThemeExtras {
  mode: HxMode; accent: HxAccent; density: HxDensity;
  r: HxModeRoles; a: HxTone; d: HxDensityMetrics;
  status: Record<"success" | "warning" | "danger", HxTone>;
  radius: number; touch: number; coarse: string; phone: string; wide: string; split: string;
}
declare module "@mui/material/styles" {
  interface Theme { hx: HxThemeExtras }
  interface ThemeOptions { hx?: HxThemeExtras }
}

export interface HermesThemeOptions { mode: HxMode; accent?: HxAccent; density?: HxDensity }

const COARSE = "@media (pointer: coarse)";
const px = (n: number) => `${Math.round(n * 100) / 100}px`;

/** The --hx-* custom properties of the active theme (subset of hermes-theme.css names, same meaning). */
export function hxCssVars(hx: HxThemeExtras): Record<string, string> {
  const { r, a, d, status } = hx;
  const v: Record<string, string> = {
    "--hx-bg": r.bg, "--hx-surface": r.surface, "--hx-raised": r.raised, "--hx-text": r.text, "--hx-quiet": r.quiet,
    "--hx-border": r.border, "--hx-border-strong": r.borderStrong, "--hx-control-border": r.controlBorder,
    "--hx-hover": r.hover, "--hx-pressed": r.pressed, "--hx-selected": a.steps[2], "--hx-on-selected": a.onSoft,
    "--hx-accent": a.solid, "--hx-accent-hover": a.solidHover, "--hx-on-accent": a.onSolid, "--hx-accent-text": a.text,
    "--hx-accent-soft": a.steps[2], "--hx-accent-border": a.steps[6], "--hx-focus": a.steps[7],
    "--hx-radius": px(hx.radius), "--hx-radius-inner": px(hx.radius - 1), "--hx-font": hxTokens.font.body,
    "--hx-mono": hxTokens.font.code, "--hx-touch": px(hx.touch), "--hx-row": px(d.row), "--hx-control": px(d.control),
    "--hx-inset-x": px(d.insetX), "--hx-inset-y": px(d.insetY), "--hx-gutter": px(d.gutter), "--hx-appbar": px(d.appbar),
    "--hx-font-m": px(d.font.m), "--hx-font-s": px(d.font.s), "--hx-font-xs": px(d.font.xs),
    "--hx-elev-1": r.elev[0], "--hx-elev-2": r.elev[1], "--hx-elev-3": r.elev[2],
  };
  r.gray.forEach((c, i) => { v[`--hx-g-${i + 1}`] = c; });
  a.steps.forEach((c, i) => { v[`--hx-a-${i + 1}`] = c; });
  for (const [role, t] of Object.entries(status)) {
    for (const s of [3, 4, 6, 7, 8]) v[`--hx-${role}-${s}`] = t.steps[s - 1];
    Object.assign(v, { [`--hx-${role}-solid`]: t.solid, [`--hx-${role}-text`]: t.text, [`--hx-${role}-on-soft`]: t.onSoft, [`--hx-on-${role}`]: t.onSolid });
  }
  return v;
}

export function createHermesTheme({ mode, accent = hxTokens.defaultAccent, density = hxTokens.defaultDensity }: HermesThemeOptions): Theme {
  const r = hxTokens.modes[mode], a = hxTokens.accent[accent][mode], d = hxTokens.density[density];
  const status = hxTokens.status[mode];
  const hx: HxThemeExtras = {
    mode, accent, density, r, a, d, status, radius: hxTokens.radius, touch: hxTokens.touch, coarse: COARSE,
    phone: `@media (max-width: ${hxTokens.phoneAt - 1}px)`, wide: `@media (min-width: ${hxTokens.sidebarAt}px)`,
    split: `@media (min-width: ${hxTokens.splitAt}px)`,
  };
  const focusRing = { outline: `${hxTokens.focus.width}px solid ${a.steps[7]}`, outlineOffset: hxTokens.focus.offset };
  const control = { height: d.control, minHeight: d.control, [COARSE]: { height: hx.touch, minHeight: hx.touch } };
  const tone = (t: HxTone) => ({ main: t.solid, dark: t.solidHover, light: t.steps[2], contrastText: t.onSolid });
  const chipTone = (t: HxTone) => ({ backgroundColor: t.steps[2], color: t.onSoft });
  const sameSize = { height: d.control, minHeight: d.control, padding: `0 ${px(d.padInline)}`, fontSize: d.font.m };

  return createTheme({
    hx,
    cssVariables: false,
    palette: {
      mode,
      primary: tone(a), success: tone(status.success), warning: tone(status.warning), error: tone(status.danger),
      info: tone(a),
      text: { primary: r.text, secondary: r.quiet, disabled: r.placeholder },
      background: { default: r.bg, paper: r.surface },
      divider: r.border,
      action: { hover: r.hover, selected: a.steps[2], focus: r.pressed, active: r.quiet, disabled: r.placeholder, disabledBackground: r.hover },
      grey: { 50: r.gray[0], 100: r.gray[1], 200: r.gray[2], 300: r.gray[3], 400: r.gray[5], 500: r.gray[7], 600: r.gray[8], 700: r.gray[9], 800: r.gray[10], 900: r.gray[11] },
    },
    shape: { borderRadius: hxTokens.radius },
    spacing: (n: number) => `${n * d.space.xs}px`,    // spacing(1) = --wa-space-xs at this density
    typography: {
      fontFamily: hxTokens.font.body, fontSize: d.font.m, htmlFontSize: 16,
      fontWeightMedium: 500, fontWeightBold: 600,
      h1: { fontSize: d.font.xl, fontWeight: 600, lineHeight: hxTokens.lineHeight.condensed, letterSpacing: 0 },
      h2: { fontSize: d.font.l, fontWeight: 600, lineHeight: hxTokens.lineHeight.condensed, letterSpacing: 0 },
      h3: { fontSize: d.font.m, fontWeight: 600, lineHeight: hxTokens.lineHeight.condensed, letterSpacing: 0 },
      body1: { fontSize: d.font.m, lineHeight: hxTokens.lineHeight.normal, letterSpacing: 0 },
      body2: { fontSize: d.font.s, lineHeight: hxTokens.lineHeight.normal, letterSpacing: 0 },
      caption: { fontSize: d.font.xs, lineHeight: hxTokens.lineHeight.normal, letterSpacing: 0, color: r.quiet },
      button: { fontSize: d.font.m, fontWeight: 500, textTransform: "none", letterSpacing: 0, lineHeight: 1.2 },
      overline: { fontSize: d.font.xs, fontWeight: 600, letterSpacing: 0, textTransform: "none", lineHeight: 1.6 },
    },
    shadows: ["none", r.elev[0], r.elev[1], ...Array(22).fill(r.elev[2])] as Theme["shadows"],
    components: {
      MuiCssBaseline: {
        styleOverrides: {
          ":root": { ...hxCssVars(hx), colorScheme: mode },
          body: { background: r.bg, color: r.text, fontSize: d.font.m, lineHeight: hxTokens.lineHeight.normal, minHeight: "100dvh" },
          ":focus-visible": focusRing,
          a: { color: a.text },
          "code, kbd, pre": { fontFamily: hxTokens.font.code, fontSize: "0.92em" },
          // inline code chip as Web Awesome's native.css draws it (not inside pre)
          ":not(pre) > code": { backgroundColor: alpha(mode === "light" ? r.gray[7] : r.gray[8], mode === "light" ? 0.25 : 0.1),
            padding: "0.125em 0.25em", borderRadius: hxTokens.radius },
          "@media (prefers-reduced-motion: reduce)": { "*, *::before, *::after": { animationDuration: "0.01ms !important", transitionDuration: "0.01ms !important" } },
        },
      },
      MuiButtonBase: { defaultProps: { disableRipple: true, disableTouchRipple: true }, styleOverrides: { root: { "&.Mui-focusVisible": focusRing } } },
      // Every Button the same height: size props are neutralised (small/large render like medium).
      MuiButton: {
        defaultProps: { disableElevation: true, variant: "outlined", color: "inherit" },
        styleOverrides: {
          // icon 1.25em + 0.75em gap and no min-width: the measured wa-button geometry
          root: { ...control, minWidth: 0, padding: `0 ${px(d.padInline)}`, borderRadius: hxTokens.radius, fontWeight: 500, whiteSpace: "nowrap", gap: "0.75em",
            "& .MuiButton-startIcon, & .MuiButton-endIcon": { margin: 0 }, "& .MuiButton-startIcon > .MuiSvgIcon-root, & .MuiButton-endIcon > .MuiSvgIcon-root": { fontSize: "1.25em" } },
          sizeSmall: sameSize, sizeLarge: sameSize,
          // MUI 9 has no compound classes (outlinedError...): combine the variant and colour classes instead.
          outlined: { borderColor: r.controlBorder, backgroundColor: r.surface, "&:hover": { backgroundColor: r.hover, borderColor: r.controlBorder },
            "&.MuiButton-colorInherit": { color: r.quiet },
            "&.MuiButton-colorError": { color: status.danger.text, borderColor: status.danger.steps[7], "&:hover": { backgroundColor: status.danger.steps[2] } },
            "&.MuiButton-colorSuccess": { color: status.success.text, borderColor: status.success.steps[7], "&:hover": { backgroundColor: status.success.steps[2] } },
            "&.MuiButton-colorPrimary": { color: a.text, borderColor: a.steps[7], "&:hover": { backgroundColor: a.steps[2] } } },
          contained: { boxShadow: "none", "&:hover": { boxShadow: "none" } },
          text: { color: r.quiet, "&:hover": { backgroundColor: r.hover } },
        },
      },
      MuiIconButton: {
        defaultProps: { size: "medium" },
        styleOverrides: {
          root: { width: d.control, height: d.control, borderRadius: hxTokens.radius, color: r.quiet, padding: 0,
            "&:hover": { backgroundColor: r.hover }, [COARSE]: { width: hx.touch, height: hx.touch } },
          sizeSmall: { width: d.control, height: d.control }, sizeLarge: { width: d.control, height: d.control },
        },
      },
      MuiToggleButtonGroup: { styleOverrides: { root: { flexWrap: "wrap" } } },
      MuiToggleButton: {
        styleOverrides: {
          root: { ...control, padding: `0 ${px(d.padInline)}`, textTransform: "none", fontSize: d.font.m, fontWeight: 500, color: r.text,
            borderColor: r.controlBorder, "&.Mui-selected, &.Mui-selected:hover": { backgroundColor: a.solid, color: a.onSolid } },
          sizeSmall: sameSize, sizeLarge: sameSize,
        },
      },
      MuiInputBase: {
        defaultProps: { size: "medium" },
        styleOverrides: {
          root: { ...control, fontSize: d.font.m, backgroundColor: r.surface, borderRadius: hxTokens.radius },
          input: { padding: `0 ${px(d.padInline)}`, height: "100%", boxSizing: "border-box", "&::placeholder": { color: r.placeholder, opacity: 1 } },
          multiline: { height: "auto", padding: `${px(d.insetY)} ${px(d.padInline)}` },
          adornedStart: { paddingLeft: d.padInline, "& .MuiInputBase-input": { paddingLeft: d.space.xs } },
          adornedEnd: { paddingRight: d.padInline, "& .MuiInputBase-input": { paddingRight: d.space.xs } },
        },
      },
      MuiOutlinedInput: {
        styleOverrides: {
          root: { "& .MuiOutlinedInput-notchedOutline": { borderColor: r.controlBorder, top: 0, "& legend": { display: "none" } },
            "&:hover .MuiOutlinedInput-notchedOutline": { borderColor: r.gray[8] },
            "&.Mui-focused .MuiOutlinedInput-notchedOutline": { borderColor: a.steps[7], borderWidth: 2 } },
          input: { padding: `0 ${px(d.padInline)}` },
        },
      },
      MuiSelect: { defaultProps: { IconComponent: ExpandMore }, styleOverrides: { select: { display: "flex", alignItems: "center", minHeight: "0 !important", paddingTop: 0, paddingBottom: 0 } } },
      // Labels sit ABOVE the control (Web Awesome style), never floating inside it.
      MuiTextField: { defaultProps: { size: "medium", variant: "outlined", slotProps: { inputLabel: { shrink: true } } } },
      MuiFormControl: { styleOverrides: { root: { gap: d.space["2xs"] } } },
      MuiInputLabel: {
        styleOverrides: { root: { position: "static", transform: "none", fontSize: d.font.m, fontWeight: 400, color: r.text, lineHeight: 1.4,
          "&.Mui-focused": { color: r.text } } },
      },
      MuiFormHelperText: { styleOverrides: { root: { margin: 0, fontSize: d.font.s, color: r.quiet } } },
      MuiFormControlLabel: { styleOverrides: { root: { marginLeft: 0, gap: d.space.xs, minHeight: 24 }, label: { fontSize: d.font.m } } },
      MuiSwitch: {
        styleOverrides: {
          root: { width: 32, height: 18, padding: 0, overflow: "visible" },
          switchBase: { padding: 0, top: 3.5, left: 3.5, "&.Mui-checked": { transform: "translateX(14px)", color: a.onSolid,
            "& + .MuiSwitch-track": { backgroundColor: a.solid, borderColor: a.solid, opacity: 1 } } },
          thumb: { width: 11, height: 11, boxShadow: "none" },
          track: { borderRadius: 9, backgroundColor: r.gray[5], border: `1px solid ${r.controlBorder}`, opacity: 1, boxSizing: "border-box" },
        },
      },
      MuiCheckbox: { defaultProps: { size: "small" }, styleOverrides: { root: { padding: 4, color: r.controlBorder } } },
      MuiRadio: { defaultProps: { size: "small" }, styleOverrides: { root: { padding: 4, color: r.controlBorder } } },
      // Status chips = Web Awesome badges: soft fill + on-soft text (the contrast-gated pair), one radius.
      MuiChip: {
        defaultProps: { size: "small" },
        styleOverrides: {
          root: { height: "auto", borderRadius: hxTokens.radius, fontSize: d.font.xs, fontWeight: 500, lineHeight: 1,
            padding: "0.25em 0.625em", border: "1px solid transparent", backgroundColor: r.gray[2], color: r.text, verticalAlign: "middle" },
          label: { padding: 0, overflow: "visible" },
          colorPrimary: chipTone(a), colorInfo: chipTone(a), colorSuccess: chipTone(status.success),
          colorWarning: chipTone(status.warning), colorError: chipTone(status.danger),
          outlined: { backgroundColor: "transparent", borderColor: r.border },
          // a chip you tap (facet chip) or whose ✕ you tap (filter pill) is a control: 44px on touch screens
          clickable: { "&:hover": { filter: "none" }, [COARSE]: { minHeight: hx.touch, padding: "0 0.9em" } },
          deletable: { [COARSE]: { minHeight: hx.touch, padding: "0 0.5em 0 0.9em", "& .MuiChip-deleteIcon": { fontSize: "1.5em" } } },
          deleteIcon: { fontSize: "1.2em", margin: "0 0 0 0.35em", color: "inherit", opacity: 0.7 },
        },
      },
      // elevation 0 by default; only Surface/Card/TableContainer draw the outline (AppBar, Alert, Drawer are Papers too)
      MuiPaper: {
        defaultProps: { elevation: 0 },
        styleOverrides: { root: { backgroundImage: "none", borderRadius: hxTokens.radius },
          outlined: { borderColor: r.border, backgroundColor: r.surface } },
      },
      MuiCard: { defaultProps: { variant: "outlined" } },
      MuiCardContent: { styleOverrides: { root: { padding: `${px(d.space.m)} ${px(d.insetX)}`, "&:last-child": { paddingBottom: d.space.m } } } },
      // Floating layers are the only raised things.
      MuiPopover: { defaultProps: { slotProps: { paper: { variant: "elevation", elevation: 2 } } } },
      MuiMenu: { defaultProps: { slotProps: { paper: { variant: "elevation", elevation: 2 } } } },
      MuiMenuItem: { styleOverrides: { root: { minHeight: d.row, fontSize: d.font.m, [COARSE]: { minHeight: hx.touch } } } },
      MuiDialog: { defaultProps: { slotProps: { paper: { variant: "elevation", elevation: 3 } } },
        styleOverrides: { paper: { backgroundColor: r.raised, borderRadius: hxTokens.radius } } },
      MuiDialogTitle: { styleOverrides: { root: { fontSize: d.font.l, fontWeight: 600, padding: `${px(d.space.m)} ${px(d.space.m)} ${px(d.space.xs)}` } } },
      MuiDialogContent: { styleOverrides: { root: { padding: `${px(d.space.xs)} ${px(d.space.m)} ${px(d.space.m)}` } } },
      MuiDialogActions: { styleOverrides: { root: { padding: `0 ${px(d.space.m)} ${px(d.space.m)}`, gap: d.space.xs, "& > :not(style) ~ :not(style)": { marginLeft: 0 } } } },
      MuiDrawer: { styleOverrides: { paper: { backgroundColor: r.surface, borderColor: r.border, backgroundImage: "none" } } },
      MuiTooltip: { styleOverrides: { tooltip: { borderRadius: hxTokens.radius, fontSize: d.font.s, backgroundColor: r.gray[11], color: r.gray[0] } } },
      MuiAlert: {
        defaultProps: { variant: "standard" },
        styleOverrides: {
          root: { borderRadius: hxTokens.radius, padding: `${px(d.font.m)}`, gap: d.space.s, fontSize: d.font.m, color: r.text, alignItems: "flex-start", lineHeight: hxTokens.lineHeight.normal },
          icon: { padding: 0, margin: 0, opacity: 1, fontSize: "1.25em", height: d.font.m * hxTokens.lineHeight.normal, alignItems: "center" },   // one text line tall
          message: { padding: 0 },
          standard: {
            "&.MuiAlert-colorWarning": { backgroundColor: status.warning.steps[2], border: `1px solid ${status.warning.steps[5]}`, "& .MuiAlert-icon": { color: status.warning.onSoft } },
            "&.MuiAlert-colorError": { backgroundColor: status.danger.steps[2], border: `1px solid ${status.danger.steps[5]}`, "& .MuiAlert-icon": { color: status.danger.onSoft } },
            "&.MuiAlert-colorSuccess": { backgroundColor: status.success.steps[2], border: `1px solid ${status.success.steps[5]}`, "& .MuiAlert-icon": { color: status.success.onSoft } },
            "&.MuiAlert-colorInfo": { backgroundColor: a.steps[2], border: `1px solid ${a.steps[5]}`, "& .MuiAlert-icon": { color: a.onSoft } },
          },
        },
      },
      // App shell (hermes-ui.css .hx-appbar / .hx-nav)
      MuiAppBar: {
        defaultProps: { position: "sticky", elevation: 0, color: "inherit" },
        styleOverrides: { root: { backgroundColor: r.surface, color: r.text, border: 0, borderRadius: 0, borderBottom: `1px solid ${r.border}`, backgroundImage: "none", boxShadow: "none" } },
      },
      MuiToolbar: {
        styleOverrides: { root: { minHeight: `${d.appbar}px !important`, gap: d.space.s, paddingLeft: `${d.gutter}px !important`, paddingRight: `${d.gutter}px !important`,
          [COARSE]: { minHeight: `${Math.max(d.appbar, hx.touch + 2 * d.insetY)}px !important` } } },
      },
      MuiListItemButton: {
        styleOverrides: { root: { borderRadius: hxTokens.radius, "&.Mui-selected": { backgroundColor: a.steps[2], color: a.onSoft },
          "&.Mui-selected:hover": { backgroundColor: a.steps[3] }, "&:hover": { backgroundColor: r.hover } } },
      },
      MuiListItemIcon: { styleOverrides: { root: { minWidth: 0, color: "inherit" } } },
      MuiBottomNavigation: { styleOverrides: { root: { height: hxTokens.bottomNav, backgroundColor: r.surface, borderTop: `1px solid ${r.border}` } } },
      MuiBottomNavigationAction: {
        styleOverrides: { root: { minWidth: 0, padding: "0 2px", color: r.text, gap: 2, "&.Mui-selected": { color: a.text } },
          label: { fontSize: 11, fontWeight: 500, "&.Mui-selected": { fontSize: 11 } } },
      },
      // a track line under the tabs, like wa-tab-group (and the strip reads as one bordered row for ui_lint)
      MuiTabs: { styleOverrides: { root: { minHeight: d.control + 2 * d.space["2xs"], borderBottom: `1px solid ${r.border}` }, indicator: { backgroundColor: a.solid } } },
      MuiTab: { styleOverrides: { root: { minHeight: d.control + 2 * d.space["2xs"], textTransform: "none", fontSize: d.font.m, fontWeight: 500, padding: `0 ${px(d.space.s)}`, minWidth: 0,
        color: r.quiet, "&.Mui-selected": { color: a.text }, [COARSE]: { minHeight: hx.touch } } } },
      MuiBreadcrumbs: { defaultProps: { separator: createElement(NavigateNext, { fontSize: "small" }) },
        styleOverrides: { root: { fontSize: d.font.m, color: r.text }, separator: { color: r.quiet, marginLeft: d.space.xs, marginRight: d.space.xs }, li: { "& a": { color: a.text, textDecoration: "none" } } } },
      // Tables (hermes-ui.css .hx-table): cell pad + inset, row height, head style, stacked under 600px with
      // <Table data-hx-stack> and <TableCell data-label="...">.
      MuiTableContainer: { defaultProps: { component: "div" },
        styleOverrides: { root: { backgroundColor: r.surface, border: `1px solid ${r.border}`, borderRadius: hxTokens.radius } } },
      MuiTable: {
        styleOverrides: {
          root: { borderCollapse: "separate", borderSpacing: 0, fontSize: d.font.s,
            "&[data-hx-stack]": { [hx.phone]: {
              "--hx-stack-key": "6.5em",   // NOT "--hx-stack-label": Emotion strips anything matching /label:/
              "& thead": { display: "none" },
              "&, & tbody, & tr, & td": { display: "block", width: "100%" },
              "& tbody tr": { position: "relative", padding: `${px(d.insetY)} ${px(d.insetX)}`, borderBottom: `1px solid ${r.border}` },
              "& tbody tr:last-child": { borderBottom: 0 },
              "& tbody tr > td, & tbody tr > td:first-of-type, & tbody tr > td:last-of-type": { height: "auto", border: 0, padding: "2px 0" },
              "& td[data-label]": { position: "relative", paddingInlineStart: "var(--hx-stack-key) !important" },
              "& td[data-label]::before": { content: "attr(data-label)", position: "absolute", insetInlineStart: 0, top: 2,
                width: `calc(var(--hx-stack-key) - ${px(d.space.xs)})`, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", color: r.quiet },
              "& td.hx-num": { textAlign: "start" },
              "& tr[data-href] a[data-hx-primary]::after": { content: '""', position: "absolute", inset: 0 },
            } },
          },
        },
      },
      MuiTableCell: {
        styleOverrides: {
          root: { padding: `${px(d.cellPad[0])} ${px(d.cellPad[1])}`, borderBottom: `1px solid ${r.border}`, fontSize: d.font.s, lineHeight: hxTokens.lineHeight.normal, color: r.text,
            "&:first-of-type": { paddingInlineStart: d.insetX }, "&:last-of-type": { paddingInlineEnd: d.insetX }, "&.hx-num": { textAlign: "end", fontVariantNumeric: "tabular-nums" } },
          head: { position: "sticky", top: 0, zIndex: 1, backgroundColor: r.tableHead, color: r.quiet, fontWeight: 600, fontSize: d.font.xs, whiteSpace: "nowrap", lineHeight: 1.6 },
          body: { height: d.row, [COARSE]: { height: Math.max(d.row, hx.touch) }, "& a": { color: r.text, fontWeight: 500, textDecoration: "none" }, "& a:hover": { textDecoration: "underline" } },
        },
      },
      MuiTableRow: {
        styleOverrides: { root: { "&:last-child > td": { borderBottom: 0 }, "&.MuiTableRow-hover:hover > *": { backgroundColor: r.hover }, "&[data-href]": { cursor: "pointer" },
          "&.Mui-selected > *": { backgroundColor: a.steps[2] } } },
      },
      MuiLink: { defaultProps: { underline: "always" }, styleOverrides: { root: { color: a.text, textDecorationColor: "currentColor" } } },
      MuiDivider: { styleOverrides: { root: { borderColor: r.border } } },
      MuiCircularProgress: { defaultProps: { size: "1.2em", thickness: 5 } },
    },
  });
}
