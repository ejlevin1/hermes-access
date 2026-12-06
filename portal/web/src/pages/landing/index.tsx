import { Alert, Box, Typography, type Theme } from "@mui/material";
import { useId, useState } from "react";
import type { AppLinkBody, PortalAppsResponse } from "../../api/generated/portal";
import { useResource } from "../../api/hooks";
import { useMe } from "../../components/AppShell";
import { EmptyState, ErrorState, Loading } from "../../components/PageStates";
import { Page, PageHeader } from "../../hermes/HxLayout";

function safeUrl(raw: string, protocols: readonly string[]): string | null {
  try {
    return protocols.includes(new URL(raw).protocol) ? raw : null;
  } catch {
    return null;
  }
}

const iconBox = (t: Theme) => ({
  flex: "none",
  width: t.hx.d.control,
  height: t.hx.d.control,
  borderRadius: "var(--hx-radius)",
  overflow: "hidden",
});

function Icon({ title, icon }: { title: string; icon: string | null | undefined }) {
  const [broken, setBroken] = useState(false);
  const src = icon ? safeUrl(icon, ["https:"]) : null;
  if (src && !broken) {
    return (
      <Box
        component="img"
        src={src}
        alt=""
        onError={() => {
          setBroken(true);
        }}
        sx={(t) => ({ ...iconBox(t), objectFit: "cover" })}
      />
    );
  }
  return (
    <Box
      aria-hidden="true"
      sx={(t) => ({
        ...iconBox(t),
        display: "grid",
        placeItems: "center",
        fontWeight: 600,
        bgcolor: "var(--hx-accent-soft)",
        color: "var(--hx-accent-text)",
      })}
    >
      {(Array.from(title.trim())[0] ?? "?").toUpperCase()}
    </Box>
  );
}

function Card({ app }: { app: AppLinkBody }) {
  const href = safeUrl(app.url, ["http:", "https:"]);
  const id = useId();
  return (
    <Box
      component={href === null ? "div" : "a"}
      data-testid="app-card"
      aria-labelledby={`${id}-title`}
      aria-describedby={app.description ? `${id}-desc` : undefined}
      {...(href === null ? { "aria-disabled": "true" } : { href })}
      sx={(t) => ({
        display: "flex",
        gap: `${String(t.hx.d.space.s)}px`,
        alignItems: "flex-start",
        height: "100%",
        boxSizing: "border-box",
        p: `${String(t.hx.d.space.m)}px`,
        border: `1px solid ${t.hx.r.border}`,
        borderRadius: "var(--hx-radius)",
        bgcolor: t.hx.r.surface,
        color: "inherit",
        textDecoration: "none",
        opacity: href === null ? 0.6 : 1,
        cursor: href === null ? "not-allowed" : "pointer",
        "&:hover": href === null ? {} : { borderColor: "var(--hx-accent-border)" },
        "&:focus-visible": { outline: "2px solid var(--hx-focus)", outlineOffset: 2 },
      })}
    >
      <Icon title={app.title} icon={app.icon} />
      <Box sx={{ minWidth: 0 }}>
        <Typography component="span" id={`${id}-title`} sx={{ display: "block", fontWeight: 600 }}>
          {app.title}
        </Typography>
        {app.description && (
          <Typography
            component="span"
            id={`${id}-desc`}
            sx={(t) => ({
              display: "-webkit-box",
              WebkitLineClamp: 1,
              WebkitBoxOrient: "vertical",
              overflow: "hidden",
              color: t.hx.r.quiet,
            })}
          >
            {app.description}
          </Typography>
        )}
        {href === null && (
          <Typography component="span" sx={(t) => ({ display: "block", color: t.hx.r.quiet })}>
            unsupported link
          </Typography>
        )}
      </Box>
    </Box>
  );
}

function Grid({ apps }: { apps: AppLinkBody[] }) {
  return (
    <Box
      component="ul"
      data-testid="apps-grid"
      sx={(t) => ({
        listStyle: "none",
        m: 0,
        p: 0,
        display: "grid",
        gap: `${String(t.hx.d.space.m)}px`,
        gridTemplateColumns: "minmax(0, 1fr)",
        gridAutoRows: "1fr",
        [t.breakpoints.up("sm")]: { gridTemplateColumns: "repeat(2, minmax(0, 1fr))" },
        [t.breakpoints.up("md")]: { gridTemplateColumns: "repeat(3, minmax(0, 1fr))" },
        [t.breakpoints.up("lg")]: { gridTemplateColumns: "repeat(4, minmax(0, 1fr))" },
      })}
    >
      {apps.map((app, i) => (
        <li key={`${app.id}-${String(i)}`}>
          <Card app={app} />
        </li>
      ))}
    </Box>
  );
}

export default function LandingPage() {
  const me = useMe();
  const res = useResource<PortalAppsResponse>("/api/me/apps");
  const who = me ? (me.name ?? me.email) : null;
  const data = res.data;
  return (
    <Page>
      <PageHeader title="Your apps" />
      {who && <Typography>Welcome, {who}.</Typography>}
      {res.state === "loading" && <Loading label="Loading your apps" />}
      {res.state === "error" && res.error && <ErrorState error={res.error} onRetry={res.reload} />}
      {data?.stale && (
        <Alert severity="warning" sx={{ my: 1 }}>
          Showing your last known apps; the access service is restarting.
          {data.cached_at && (
            <>
              {" "}
              Last updated{" "}
              <time data-testid="stale-time" dateTime={data.cached_at}>
                {new Date(data.cached_at).toLocaleString()}
              </time>
              .
            </>
          )}
        </Alert>
      )}
      {data &&
        ((data.apps ?? []).length === 0 ? (
          <EmptyState title="No apps yet">Ask an admin to give you access.</EmptyState>
        ) : (
          <Grid apps={data.apps ?? []} />
        ))}
    </Page>
  );
}
