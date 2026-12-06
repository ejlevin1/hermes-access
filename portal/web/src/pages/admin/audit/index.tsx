import {
  Box,
  Chip,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableRow,
  TextField,
  type ChipProps,
} from "@mui/material";
import { useSearchParams } from "react-router";
import type { AuditEntryBody, AuditResponse } from "../../../api/generated/access";
import { useResource } from "../../../api/hooks";
import { EmptyState, ErrorState, Loading } from "../../../components/PageStates";
import { Page, PageHeader, Surface } from "../../../hermes/HxLayout";

const LIMITS = ["50", "200", "500"];
const DEFAULT_LIMIT = "200";
const OUTCOME_COLOR: Record<string, ChipProps["color"]> = {
  applied: "success",
  rejected: "error",
  denied: "error",
  "dry-run": "default",
};

function EntryRow({ e }: { e: AuditEntryBody }) {
  const ops = e.ops ?? [];
  return (
    <TableRow>
      <TableCell data-label="Time">
        <time dateTime={e.at}>{e.at}</time>
      </TableCell>
      <TableCell data-label="Actor">
        {e.actor_kind} {e.actor_name}
      </TableCell>
      <TableCell data-label="Via">{e.via ?? ""}</TableCell>
      <TableCell data-label="Outcome">
        <Chip label={e.outcome} color={OUTCOME_COLOR[e.outcome] ?? "default"} />
      </TableCell>
      <TableCell data-label="Reason">{e.reason}</TableCell>
      <TableCell data-label="Ops">
        {ops.length === 0 ? (
          "0"
        ) : (
          <details>
            <summary>{`${String(ops.length)} ${ops.length === 1 ? "op" : "ops"}`}</summary>
            <ul>
              {ops.map((op, i) => (
                <li key={`${String(i)}-${op}`}>{op}</li>
              ))}
            </ul>
          </details>
        )}
      </TableCell>
    </TableRow>
  );
}

export default function AuditPage() {
  const [params, setParams] = useSearchParams();
  const since = params.get("since") ?? "";
  const who = params.get("who") ?? "";
  const limit = params.get("limit") ?? DEFAULT_LIMIT;

  const query = new URLSearchParams({ limit });
  if (since) query.set("since", since);
  if (who) query.set("who", who);
  const res = useResource<AuditResponse>(`/admin/api/audit?${query.toString()}`);
  const entries = res.data?.entries ?? [];

  function setParam(key: string, value: string) {
    const next = new URLSearchParams(params);
    if (value === "") next.delete(key);
    else next.set(key, value);
    setParams(next);
  }

  return (
    <Page>
      <PageHeader title="Audit" />
      <Surface pad>
        <Box
          component="form"
          role="search"
          aria-label="Audit filters"
          onSubmit={(e) => {
            e.preventDefault();
          }}
          sx={(t) => ({ display: "flex", flexWrap: "wrap", gap: `${String(t.hx.d.space.s)}px` })}
        >
          <TextField
            label="Since"
            type="datetime-local"
            value={since}
            onChange={(e) => {
              setParam("since", e.target.value);
            }}
            slotProps={{ inputLabel: { shrink: true } }}
          />
          <TextField
            label="Who"
            value={who}
            onChange={(e) => {
              setParam("who", e.target.value);
            }}
          />
          <TextField
            label="Limit"
            select
            value={limit}
            onChange={(e) => {
              setParam("limit", e.target.value);
            }}
            slotProps={{ select: { native: true } }}
          >
            {LIMITS.map((l) => (
              <option key={l} value={l}>
                {l}
              </option>
            ))}
          </TextField>
        </Box>
      </Surface>
      <div aria-live="polite">
        {res.state === "loading" && <Loading label="Loading audit" />}
        {res.state === "error" && res.error && <ErrorState error={res.error} onRetry={res.reload} />}
        {res.state === "ready" && entries.length === 0 && (
          <EmptyState title="No audit entries">Nothing matches these filters yet.</EmptyState>
        )}
      </div>
      {res.state === "ready" && entries.length > 0 && (
        <Surface>
          <Table data-hx-stack aria-label="Audit entries">
            <TableHead>
              <TableRow>
                <TableCell>Time</TableCell>
                <TableCell>Actor</TableCell>
                <TableCell>Via</TableCell>
                <TableCell>Outcome</TableCell>
                <TableCell>Reason</TableCell>
                <TableCell>Ops</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {entries.map((e, i) => (
                <EntryRow key={`${e.at}-${String(i)}`} e={e} />
              ))}
            </TableBody>
          </Table>
        </Surface>
      )}
    </Page>
  );
}
