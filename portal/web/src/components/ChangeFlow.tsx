// ChangeFlow -- the one write path of the admin UI: preview -> impact + checks -> reason -> apply.
//   <ChangeFlow title="Add Bob to household" ops={[op]} open={open} onClose={close} onApplied={reload} />
// POST changes:preview on open; ownership issues, validation issues and failing tests block Apply; Apply
// POSTs changes with the previewed `expected_generation` and the (required) reason. 409 generation_moved
// re-previews automatically and keeps the reason; 409 owned shows the LockedNotice. On success it calls
// onApplied(result) and then onClose(); the opener gets focus back (MUI Dialog).
import {
  Alert,
  Box,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  TextField,
  Typography,
} from "@mui/material";
import { useEffect, useId, useRef, useState } from "react";
import { apiPost, type ApiError } from "../api/client";
import type {
  ChangesPreviewRequest,
  ChangesPreviewResponse,
  ChangesRequest,
  ChangesResponse,
  ImpactEntryBody,
} from "../api/generated/access";
import { LiveRegion } from "./LiveRegion";
import { LockedNotice } from "./LockedNotice";
import { ErrorState, Loading } from "./PageStates";

/** One op of a change set (the tagged union of the API's ops). */
export type ChangeOp = ChangesPreviewRequest["ops"][number];
/** A non-empty list of ops (the schema requires at least one). */
export type ChangeOps = ChangesPreviewRequest["ops"];

export interface ChangeFlowProps {
  title: string;
  ops: ChangeOps;
  open: boolean;
  onClose: () => void;
  onApplied: (result: ChangesResponse) => void;
}

export function ChangeFlow({ title, ops, open, onClose, onApplied }: ChangeFlowProps) {
  const titleId = useId();
  return (
    <Dialog open={open} onClose={onClose} aria-labelledby={titleId} fullWidth maxWidth="sm">
      <DialogTitle id={titleId}>{title}</DialogTitle>
      {/* Mounted per opening, so every opening starts from a fresh preview and an empty reason. */}
      {open && <ChangeFlowBody ops={ops} onClose={onClose} onApplied={onApplied} />}
    </Dialog>
  );
}

type Preview = { key: number; result: ChangesPreviewResponse } | { key: number; error: ApiError };

/** `value` with a stable identity while its JSON stays equal (callers often pass a fresh `ops` array). */
function useStableValue<T>(value: T): T {
  const [stable, setStable] = useState(value);
  if (stable !== value && JSON.stringify(stable) !== JSON.stringify(value)) {
    setStable(value);
    return value;
  }
  return stable;
}

function ChangeFlowBody({ ops: opsProp, onClose, onApplied }: Omit<ChangeFlowProps, "title" | "open">) {
  const ops = useStableValue(opsProp);
  const reasonId = useId();
  const reasonRef = useRef<HTMLInputElement>(null);
  const [previewKey, setPreviewKey] = useState(0);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [reason, setReason] = useState("");
  const [reasonMissing, setReasonMissing] = useState(false);
  const [applying, setApplying] = useState(false);
  const [applyError, setApplyError] = useState<ApiError | null>(null);
  const [moved, setMoved] = useState(false);

  useEffect(() => {
    let live = true;
    const body: ChangesPreviewRequest = { ops };
    void apiPost<ChangesPreviewResponse>("/admin/api/changes:preview", body).then((r) => {
      if (live) setPreview(r.ok ? { key: previewKey, result: r.data } : { key: previewKey, error: r });
    });
    return () => {
      live = false;
    };
  }, [ops, previewKey]);

  const current = preview?.key === previewKey ? preview : null;
  const result = current && "result" in current ? current.result : null;

  useEffect(() => {
    if (result) reasonRef.current?.focus();
  }, [result]);

  const ownershipIssues = result?.ownership ?? [];
  const problems = [
    ...(result?.validation ?? []).map((i) => i.message),
    ...(result?.tests ?? [])
      .filter((t) => !t.passed)
      .map((t) => `Test failed: ${t.name} (${t.app}, expects ${t.expect})`),
  ];
  const blocked =
    !result ||
    !result.valid ||
    ownershipIssues.length > 0 ||
    problems.length > 0 ||
    applyError?.kind === "owned";

  function rePreview() {
    setApplyError(null);
    setPreviewKey((k) => k + 1);
  }

  async function apply() {
    if (!result || blocked || applying) return;
    if (!reason.trim()) {
      setReasonMissing(true);
      reasonRef.current?.focus();
      return;
    }
    setApplying(true);
    setApplyError(null);
    const body: ChangesRequest = { ops, reason: reason.trim(), expected_generation: result.generation };
    const r = await apiPost<ChangesResponse>("/admin/api/changes", body);
    setApplying(false);
    if (r.ok && r.data.applied) {
      onApplied(r.data);
      onClose();
    } else if (r.ok) {
      setApplyError({
        ok: false,
        kind: "other",
        status: 200,
        code: "not_applied",
        message: "The change was not applied.",
      });
    } else if (r.kind === "generation_moved") {
      setMoved(true);
      rePreview();
    } else {
      setApplyError(r);
    }
  }

  const impact = result?.impact;
  const announce = result
    ? `Preview ready: ${String(impact?.gained?.length ?? 0)} gains access, ${String(impact?.lost?.length ?? 0)} lose access.`
    : "";

  return (
    <>
      <DialogContent
        sx={(t) => ({ display: "flex", flexDirection: "column", gap: `${String(t.hx.d.space.m)}px` })}
      >
        <LiveRegion testId="changeflow-live">{announce}</LiveRegion>
        {moved && (
          <Alert severity="info">
            The data changed since the preview; here is the new impact. Check it and apply again.
          </Alert>
        )}
        {!current && <Loading label="Previewing the change" />}
        {current && "error" in current && <ErrorState error={current.error} onRetry={rePreview} level={3} />}
        {result && (
          <>
            <ImpactList label="Gains access" entries={impact?.gained ?? []} />
            <ImpactList label="Loses access" entries={impact?.lost ?? []} />
            <Typography sx={(t) => ({ color: t.hx.r.quiet, fontSize: t.hx.d.font.s })}>
              {String(impact?.evaluated ?? 0)} access decisions checked.
            </Typography>
            {ownershipIssues.length > 0 && (
              <LockedNotice message={ownershipIssues.map((i) => i.message).join(" ")} />
            )}
            {problems.length > 0 && <ProblemList problems={problems} />}
          </>
        )}
        {applyError && <ErrorState error={applyError} level={3} />}
        <TextField
          id={reasonId}
          inputRef={reasonRef}
          label="Reason"
          required
          value={reason}
          onChange={(e) => {
            setReason(e.target.value);
            if (e.target.value.trim()) setReasonMissing(false);
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              void apply();
            }
          }}
          error={reasonMissing}
          helperText={
            reasonMissing ? "A reason is required; it goes into the audit log." : "Goes into the audit log."
          }
        />
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Button
          variant="contained"
          color="primary"
          disabled={blocked || applying}
          onClick={() => {
            void apply();
          }}
        >
          Apply
        </Button>
      </DialogActions>
    </>
  );
}

function resourceLabel(e: ImpactEntryBody): string {
  return `${e.resource.type.replace(/^Hermes::/, "")} ${e.resource.id}`;
}

function ImpactList({ label, entries }: { label: string; entries: ImpactEntryBody[] }) {
  const id = useId();
  return (
    <Box sx={(t) => ({ display: "flex", flexDirection: "column", gap: `${String(t.hx.d.space["2xs"])}px` })}>
      <Typography id={id} component="h3" variant="h3">
        {label} ({entries.length})
      </Typography>
      {entries.length === 0 ? (
        <Typography sx={(t) => ({ color: t.hx.r.quiet })}>Nobody.</Typography>
      ) : (
        <Box component="ul" aria-label={label} sx={{ m: 0, pl: 3 }}>
          {entries.map((e) => (
            <li key={`${e.principal} ${e.action} ${e.resource.type} ${e.resource.id}`}>
              {e.principal} · {e.action} · {resourceLabel(e)}
            </li>
          ))}
        </Box>
      )}
    </Box>
  );
}

function ProblemList({ problems }: { problems: string[] }) {
  return (
    <Alert severity="error" role="group" aria-label="Problems found">
      <Box component="ul" aria-label="Problems" sx={{ m: 0, pl: 3 }}>
        {problems.map((p) => (
          <li key={p}>{p}</li>
        ))}
      </Box>
    </Alert>
  );
}
