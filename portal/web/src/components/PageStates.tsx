// PageStates -- the loading, empty and error states every page renders (one look, one wording).
// ErrorState renders the UI state for each ApiError kind ("UI states by response").
import { Alert, AlertTitle, Box, Button, CircularProgress, Link, Typography } from "@mui/material";
import type { ReactNode } from "react";
import { Link as RouterLink } from "react-router";
import type { ApiError } from "../api/client";
import { browser } from "../browser";
import { Surface } from "../hermes/HxLayout";
import { LockedNotice } from "./LockedNotice";

type Level = 1 | 2 | 3;
const TAG = { 1: "h1", 2: "h2", 3: "h3" } as const;

export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <Box
      role="status"
      aria-live="polite"
      sx={(t) => ({
        display: "flex",
        alignItems: "center",
        gap: `${String(t.hx.d.space.s)}px`,
        p: `${String(t.hx.d.space.m)}px 0`,
        color: t.hx.r.quiet,
      })}
    >
      <CircularProgress aria-label={label} />
      <span>{label}</span>
    </Box>
  );
}

export function EmptyState({
  title,
  children,
  action,
  level = 2,
}: {
  title: ReactNode;
  children?: ReactNode;
  action?: ReactNode;
  level?: Level;
}) {
  return (
    <Surface pad>
      <Box
        sx={(t) => ({
          display: "flex",
          flexDirection: "column",
          alignItems: "flex-start",
          gap: `${String(t.hx.d.space.xs)}px`,
        })}
      >
        <Typography component={TAG[level]} variant="h3">
          {title}
        </Typography>
        {children && <Typography sx={(t) => ({ color: t.hx.r.quiet })}>{children}</Typography>}
        {action}
      </Box>
    </Surface>
  );
}

/** Banner for 502/503/network: the BFF or the plugin gateway is down. */
export function GatewayBanner({ onRetry }: { onRetry?: () => void }) {
  return (
    <Alert
      severity="warning"
      action={
        onRetry && (
          <Button color="inherit" onClick={onRetry}>
            Try again
          </Button>
        )
      }
    >
      The access gateway is unreachable. What you see may be missing or out of date.
    </Alert>
  );
}

/** A titled full-width state: heading + text + optional action. */
function Titled({ level, title, children }: { level: Level; title: string; children: ReactNode }) {
  return (
    <Surface pad>
      <Box
        sx={(t) => ({
          display: "flex",
          flexDirection: "column",
          alignItems: "flex-start",
          gap: `${String(t.hx.d.space.s)}px`,
        })}
      >
        <Typography component={TAG[level]} variant={level === 1 ? "h1" : "h2"}>
          {title}
        </Typography>
        {children}
      </Box>
    </Surface>
  );
}

function RetryButton({ onRetry }: { onRetry?: () => void }) {
  if (!onRetry) return null;
  return (
    <Button color="inherit" onClick={onRetry}>
      Try again
    </Button>
  );
}

export function ErrorState({
  error,
  onRetry,
  level = 2,
}: {
  error: ApiError;
  onRetry?: () => void;
  level?: Level;
}) {
  switch (error.kind) {
    case "auth":
      return (
        <Titled level={level} title="Your sign-in expired">
          <Typography>Sign in again to continue where you left off.</Typography>
          <Button
            variant="contained"
            color="primary"
            onClick={() => {
              browser.reload();
            }}
          >
            Sign in again
          </Button>
        </Titled>
      );
    case "disabled":
      return (
        <Titled level={level} title="Your access is disabled">
          <Typography>Ask an admin of this household to turn your access back on.</Typography>
        </Titled>
      );
    case "admin_required":
      return (
        <Titled level={level} title="Admins only">
          <Typography>This part of the portal is for admins.</Typography>
          <Link component={RouterLink} to="/">
            Go to your apps
          </Link>
        </Titled>
      );
    case "not_found":
      return (
        <Titled level={level} title="Not found">
          <Typography>{error.message}</Typography>
        </Titled>
      );
    case "owned":
      return <LockedNotice message={error.message} />;
    case "unavailable":
      return <GatewayBanner onRetry={onRetry} />;
    case "rate_limited":
      return (
        <Alert severity="warning" action={<RetryButton onRetry={onRetry} />}>
          Too many requests, try again in a minute.
        </Alert>
      );
    case "validation":
      return (
        <Alert severity="error">
          <AlertTitle>The request was rejected</AlertTitle>
          {error.message}
        </Alert>
      );
    case "generation_moved":
    case "other":
      return (
        <Alert severity="error" action={<RetryButton onRetry={onRetry} />}>
          <AlertTitle>Something went wrong</AlertTitle>
          {error.message}
        </Alert>
      );
  }
}
