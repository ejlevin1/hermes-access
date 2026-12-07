// AppShell -- the frame of every page: slim app bar ("Hermes", the caller's email from /api/me, "Log out" link from /api/me/session, display menu);
// under /admin/* also the left nav (a drawer below 900 px) with a link back to "/". /api/me auth/disabled errors
// replace the page with the matching full-page state; a gateway outage shows the banner above the page.
import ArrowBack from "@mui/icons-material/ArrowBack";
import Check from "@mui/icons-material/Check";
import Menu from "@mui/icons-material/Menu";
import Tune from "@mui/icons-material/Tune";
import {
  AppBar,
  Box,
  Divider,
  Drawer,
  IconButton,
  Link,
  ListItemButton,
  ListItemIcon,
  ListSubheader,
  Menu as MuiMenu,
  MenuItem,
  Toolbar,
  Typography,
  type Theme,
} from "@mui/material";
import { createContext, useContext, useState, type ReactNode } from "react";
import { NavLink, Outlet, Link as RouterLink } from "react-router";
import type { MeResponse } from "../api/generated/access";
import type { PortalSessionInfo } from "../api/generated/portal";
import { useResource } from "../api/hooks";
import { Page } from "../hermes/HxLayout";
import { HX_OPTIONS, setPref, useHxPrefs } from "../hermes/prefs";
import { ADMIN_NAV } from "../routes";
import { ErrorState, GatewayBanner } from "./PageStates";

const MeContext = createContext<MeResponse | undefined>(undefined);

/** The signed-in user from /api/me (undefined while loading or on error). */
export function useMe(): MeResponse | undefined {
  return useContext(MeContext);
}

export type AppShellVariant = "landing" | "admin";

export function AppShell({
  variant = "landing",
  children,
}: {
  variant?: AppShellVariant;
  children?: ReactNode;
}) {
  const me = useResource<MeResponse>("/api/me");
  const session = useResource<PortalSessionInfo>("/api/me/session");
  const logoutUrl = session.data?.logout_url ?? "";
  const [drawer, setDrawer] = useState(false);
  const admin = variant === "admin";
  const fullPage = me.error && (me.error.kind === "auth" || me.error.kind === "disabled") ? me.error : null;
  const content = children ?? <Outlet />;

  return (
    <MeContext.Provider value={me.data}>
      <Box
        sx={(t) => ({
          display: "grid",
          minHeight: "100dvh",
          gridTemplate: `"bar" auto "main" 1fr / minmax(0, 1fr)`,
          ...(admin && {
            [t.hx.wide]: { gridTemplate: `"bar bar" auto "nav main" 1fr / 14rem minmax(0, 1fr)` },
          }),
        })}
      >
        <AppBar sx={{ gridArea: "bar", pt: "env(safe-area-inset-top)" }}>
          <Toolbar disableGutters sx={(t) => ({ gap: `${String(t.hx.d.space.xs)}px` })}>
            {admin && (
              <IconButton
                aria-label="Open navigation"
                onClick={() => {
                  setDrawer(true);
                }}
                sx={(t) => ({ [t.hx.wide]: { display: "none" } })}
              >
                <Menu />
              </IconButton>
            )}
            <Link
              component={RouterLink}
              to="/"
              underline="none"
              color="inherit"
              sx={(t) => ({ fontSize: t.hx.d.font.l, fontWeight: 600, whiteSpace: "nowrap" })}
            >
              Hermes
            </Link>
            <Box sx={{ flex: 1 }} />
            {me.data && (
              <Typography
                component="span"
                data-testid="me-email"
                sx={(t) => ({
                  color: t.hx.r.quiet,
                  fontSize: t.hx.d.font.s,
                  minWidth: 0,
                  overflowWrap: "anywhere",
                })}
              >
                {me.data.email}
              </Typography>
            )}
            {logoutUrl && (
              <Link
                href={logoutUrl}
                variant="body2"
                color="inherit"
                sx={(t) => ({
                  flex: "none",
                  whiteSpace: "nowrap",
                  px: `${String(t.hx.d.space["2xs"])}px`,
                  [t.hx.coarse]: { minHeight: t.hx.touch, display: "inline-flex", alignItems: "center" },
                })}
              >
                Log out
              </Link>
            )}
            <DisplayMenu />
          </Toolbar>
        </AppBar>
        {admin && (
          <Box
            component="nav"
            aria-label="Admin"
            data-hx="nav"
            sx={(t) => ({
              gridArea: "nav",
              display: "flex",
              flexDirection: "column",
              position: "sticky",
              alignSelf: "start",
              top: t.hx.d.appbar,
              height: `calc(100dvh - ${String(t.hx.d.appbar)}px)`,
              overflowY: "auto",
              p: `${String(t.hx.d.space.s)}px ${String(t.hx.d.space.xs)}px`,
              bgcolor: t.hx.r.surface,
              borderRight: `1px solid ${t.hx.r.border}`,
              [t.breakpoints.down("md")]: { display: "none" },
            })}
          >
            <AdminNav />
          </Box>
        )}
        {admin && (
          <Drawer
            open={drawer}
            onClose={() => {
              setDrawer(false);
            }}
          >
            <Box
              component="nav"
              aria-label="Admin"
              sx={(t) => ({
                display: "flex",
                flexDirection: "column",
                p: `${String(t.hx.d.space.s)}px`,
                minWidth: "16rem",
              })}
            >
              <AdminNav
                onNavigate={() => {
                  setDrawer(false);
                }}
              />
            </Box>
          </Drawer>
        )}
        <Box component="main" sx={{ gridArea: "main", minWidth: 0 }}>
          {fullPage ? (
            <Page narrow>
              <ErrorState error={fullPage} level={1} />
            </Page>
          ) : (
            <>
              {me.error?.kind === "unavailable" && (
                <Box sx={(t) => ({ p: `${String(t.hx.d.gutter)}px ${String(t.hx.d.gutter)}px 0` })}>
                  <GatewayBanner onRetry={me.reload} />
                </Box>
              )}
              {content}
            </>
          )}
        </Box>
      </Box>
    </MeContext.Provider>
  );
}

function AdminNav({ onNavigate }: { onNavigate?: () => void }) {
  const item = (t: Theme) => ({
    flex: "none",
    gap: `${String(t.hx.d.space.xs)}px`,
    minHeight: t.hx.d.navItem,
    px: `${String(t.hx.d.space.s)}px`,
    py: 0,
    fontSize: t.hx.d.font.s,
    fontWeight: 500,
    [t.hx.coarse]: { minHeight: t.hx.touch },
    "&.active": { bgcolor: t.hx.a.steps[2], color: t.hx.a.onSoft },
    "& svg": { fontSize: "1.1em" },
  });
  return (
    <>
      <ListItemButton component={RouterLink} to="/" onClick={onNavigate} sx={item}>
        <ListItemIcon>
          <ArrowBack />
        </ListItemIcon>
        <span>Your apps</span>
      </ListItemButton>
      <Divider sx={(t) => ({ my: `${String(t.hx.d.space.xs)}px` })} />
      {ADMIN_NAV.map((n) => (
        <ListItemButton
          key={n.path}
          component={NavLink}
          to={`/admin/${n.path}`}
          onClick={onNavigate}
          sx={item}
        >
          <ListItemIcon>{n.icon}</ListItemIcon>
          <span>{n.label}</span>
        </ListItemButton>
      ))}
    </>
  );
}

const THEME_LABELS = { light: "Light", dark: "Dark", system: "System" } as const;

/** Theme + density choices (same keys as hermes-boot.js, so they carry across Hermes apps). */
function DisplayMenu() {
  const prefs = useHxPrefs();
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);
  const close = () => {
    setAnchor(null);
  };
  return (
    <>
      <IconButton
        aria-label="Display settings"
        aria-haspopup="menu"
        aria-expanded={anchor ? "true" : undefined}
        onClick={(e) => {
          setAnchor(e.currentTarget);
        }}
      >
        <Tune />
      </IconButton>
      <MuiMenu anchorEl={anchor} open={anchor !== null} onClose={close}>
        <ListSubheader>Theme</ListSubheader>
        {HX_OPTIONS.theme.map((v) => (
          <MenuItem
            key={v}
            role="menuitemradio"
            aria-checked={prefs.theme === v}
            onClick={() => {
              setPref("theme", v);
              close();
            }}
          >
            <ListItemIcon>{prefs.theme === v ? <Check /> : null}</ListItemIcon>
            {THEME_LABELS[v]}
          </MenuItem>
        ))}
        <ListSubheader>Density</ListSubheader>
        {HX_OPTIONS.density.map((v) => (
          <MenuItem
            key={v}
            role="menuitemradio"
            aria-checked={prefs.density === v}
            onClick={() => {
              setPref("density", v);
              close();
            }}
          >
            <ListItemIcon>{prefs.density === v ? <Check /> : null}</ListItemIcon>
            {v.charAt(0).toUpperCase() + v.slice(1)}
          </MenuItem>
        ))}
      </MuiMenu>
    </>
  );
}
