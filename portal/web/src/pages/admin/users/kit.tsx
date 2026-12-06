// Shared helpers of the people pages (Users, Roles, Groups, Default roles): entity refs, the ChangeFlow
// opener, the multi-resource gate, the `?<key>=` drawer state, a result toast and small dialogs.
import {
  Alert,
  Box,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogContentText,
  DialogTitle,
  Drawer,
  Snackbar,
  Typography,
  type Theme,
} from "@mui/material";
import { useCallback, useId, useState, type ReactNode } from "react";
import { useSearchParams } from "react-router";
import type { ApiError } from "../../../api/client";
import type { Resource } from "../../../api/hooks";
import type { EntityRefBody } from "../../../api/generated/access";
import { ChangeFlow, type ChangeOps } from "../../../components/ChangeFlow";
import { ErrorState, Loading } from "../../../components/PageStates";

export const userRef = (email: string): EntityRefBody => ({ type: "Hermes::User", id: email });
export const roleRef = (id: string): EntityRefBody => ({ type: "Hermes::Role", id });
export const groupRef = (id: string): EntityRefBody => ({ type: "Hermes::Group", id });

export function assignOp(member: EntityRefBody, parent: EntityRefBody) {
  return { op: "assign_membership" as const, member, parent };
}
export function removeOp(member: EntityRefBody, parent: EntityRefBody) {
  return { op: "remove_membership" as const, member, parent };
}

/** `ask(title, ops)` opens ChangeFlow; `flow` must be rendered once by the page. */
export function useChange(onApplied: () => void) {
  const [pending, setPending] = useState<{ title: string; ops: ChangeOps } | null>(null);
  const ask = useCallback((title: string, ops: ChangeOps) => {
    setPending({ title, ops });
  }, []);
  const flow = pending && (
    <ChangeFlow
      title={pending.title}
      ops={pending.ops}
      open
      onClose={() => {
        setPending(null);
      }}
      onApplied={onApplied}
    />
  );
  return { ask, flow };
}

/** Loading / error (first failing resource) / children, once every resource is ready. */
export function Gate({ resources, children }: { resources: Resource<unknown>[]; children: ReactNode }) {
  const failed = resources.find((r) => r.state === "error");
  if (failed?.error) {
    return (
      <ErrorState
        error={failed.error}
        onRetry={() => {
          resources.forEach((r) => {
            r.reload();
          });
        }}
      />
    );
  }
  if (resources.some((r) => r.state !== "ready")) return <Loading />;
  return <>{children}</>;
}

/** One `?key=value` URL param, pushed so Back closes it. */
export function useQueryParam(key: string): [string | null, (v: string | null) => void] {
  const [params, setParams] = useSearchParams();
  const value = params.get(key);
  const set = useCallback(
    (v: string | null) => {
      setParams((p) => {
        const next = new URLSearchParams(p);
        if (v === null) next.delete(key);
        else next.set(key, v);
        return next;
      });
    },
    [key, setParams],
  );
  return [value, set];
}

export function useToast() {
  const [toast, setToast] = useState<{ severity: "success" | "error"; text: string } | null>(null);
  const node = (
    <Snackbar
      open={toast !== null}
      autoHideDuration={8000}
      onClose={() => {
        setToast(null);
      }}
    >
      <Alert
        severity={toast?.severity ?? "success"}
        onClose={() => {
          setToast(null);
        }}
      >
        {toast?.text}
      </Alert>
    </Snackbar>
  );
  return { show: setToast, node };
}

export function errorText(e: ApiError): string {
  return e.message || `Request failed (${String(e.status)}).`;
}

export function ConfirmDialog({
  title,
  text,
  confirm,
  onConfirm,
  onClose,
}: {
  title: string;
  text: ReactNode;
  confirm: string;
  onConfirm: () => void;
  onClose: () => void;
}) {
  const id = useId();
  return (
    <Dialog open onClose={onClose} aria-labelledby={id}>
      <DialogTitle id={id}>{title}</DialogTitle>
      <DialogContent>
        <DialogContentText>{text}</DialogContentText>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="contained" color="primary" onClick={onConfirm}>
          {confirm}
        </Button>
      </DialogActions>
    </Dialog>
  );
}

/** A small form dialog: fields as children, submit on the button or Enter. */
export function FormDialog({
  title,
  submit,
  disabled,
  onSubmit,
  onClose,
  children,
}: {
  title: string;
  submit: string;
  disabled?: boolean;
  onSubmit: () => void;
  onClose: () => void;
  children: ReactNode;
}) {
  const id = useId();
  return (
    <Dialog open onClose={onClose} aria-labelledby={id} fullWidth maxWidth="xs">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (!disabled) onSubmit();
        }}
      >
        <DialogTitle id={id}>{title}</DialogTitle>
        <DialogContent
          sx={(t) => ({
            display: "flex",
            flexDirection: "column",
            gap: `${String(t.hx.d.space.m)}px`,
            pt: `${String(t.hx.d.space.xs)}px !important`,
          })}
        >
          {children}
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="contained" color="primary" disabled={disabled}>
            {submit}
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}

/** Right-hand drawer (full width on phones) that closes on Escape/backdrop and through its Close button. */
export function SideDrawer({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  return (
    <Drawer
      anchor="right"
      open
      onClose={onClose}
      slotProps={{
        paper: {
          role: "dialog",
          "aria-label": title,
          sx: (t: Theme) => ({
            width: 480,
            maxWidth: "100%",
            p: `${String(t.hx.d.gutter)}px`,
            gap: `${String(t.hx.d.space.m)}px`,
            display: "flex",
            flexDirection: "column",
          }),
        },
      }}
    >
      <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
        <Typography variant="h2" sx={{ flex: 1, minWidth: 0, overflowWrap: "anywhere" }}>
          {title}
        </Typography>
        <Button onClick={onClose}>Close</Button>
      </Box>
      {children}
    </Drawer>
  );
}
