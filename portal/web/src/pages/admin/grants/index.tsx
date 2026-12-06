// Grants: the Cedar policies. Admin policies can be switched and removed; app-owned ones only switched.
// Every write is an op through ChangeFlow, then the list reloads.
import DeleteOutlined from "@mui/icons-material/DeleteOutlined";
import ExpandLess from "@mui/icons-material/ExpandLess";
import ExpandMore from "@mui/icons-material/ExpandMore";
import {
  Box,
  Button,
  Collapse,
  IconButton,
  Switch,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
} from "@mui/material";
import { useMemo, useState } from "react";
import { useResource } from "../../../api/hooks";
import type {
  GroupsResponse,
  PoliciesResponse,
  PolicyBody,
  RolesResponse,
  UsersResponse,
} from "../../../api/generated/access";
import { ChangeFlow, type ChangeOps } from "../../../components/ChangeFlow";
import { groupOption, roleOption, userOption } from "../../../components/EntityPicker";
import { LockedAction, OwnerChip } from "../../../components/OwnerChip";
import { EmptyState, ErrorState, Loading } from "../../../components/PageStates";
import { Page, PageHeader } from "../../../hermes/HxLayout";
import { GrantBuilder } from "./GrantBuilder";
import { actionIds } from "./grant";

interface Change {
  title: string;
  ops: ChangeOps;
}

function PolicyRow({ policy, onChange }: { policy: PolicyBody; onChange: (c: Change) => void }) {
  const [open, setOpen] = useState(false);
  const enabled = policy.enabled ?? true;
  return (
    <TableRow>
      <TableCell data-label="Id">{policy.id}</TableCell>
      <TableCell data-label="Owner">
        <OwnerChip owner={policy.owner} />
      </TableCell>
      <TableCell data-label="Enabled">
        <Switch
          checked={enabled}
          slotProps={{ input: { "aria-label": `Enabled ${policy.id}`, role: "switch" } }}
          onChange={() => {
            onChange({
              title: `${enabled ? "Disable" : "Enable"} ${policy.id}`,
              ops: [{ op: "set_policy_enabled", id: policy.id, enabled: !enabled }],
            });
          }}
        />
      </TableCell>
      <TableCell data-label="Policy">
        <Button
          aria-expanded={open}
          aria-label={`${open ? "Hide" : "Show"} Cedar ${policy.id}`}
          endIcon={open ? <ExpandLess /> : <ExpandMore />}
          onClick={() => {
            setOpen((o) => !o);
          }}
        >
          Cedar
        </Button>
        <Collapse in={open} unmountOnExit>
          <Box component="pre" sx={{ fontFamily: "var(--hx-mono)", whiteSpace: "pre-wrap", margin: 0 }}>
            {policy.text}
          </Box>
        </Collapse>
      </TableCell>
      <TableCell data-label="Actions">
        <LockedAction owner={policy.owner}>
          <IconButton
            aria-label={`Delete ${policy.id}`}
            onClick={() => {
              onChange({ title: `Delete ${policy.id}`, ops: [{ op: "remove_policy", id: policy.id }] });
            }}
          >
            <DeleteOutlined />
          </IconButton>
        </LockedAction>
      </TableCell>
    </TableRow>
  );
}

export default function GrantsPage() {
  const policies = useResource<PoliciesResponse>("/admin/api/policies");
  const users = useResource<UsersResponse>("/admin/api/users");
  const groups = useResource<GroupsResponse>("/admin/api/groups");
  const roles = useResource<RolesResponse>("/admin/api/roles");
  const [change, setChange] = useState<Change | null>(null);
  const [building, setBuilding] = useState(false);
  const [lastOps, setLastOps] = useState<ChangeOps | null>(null);

  const list = policies.data?.policies;
  const suggestions = useMemo(() => actionIds((list ?? []).map((p) => p.text)), [list]);

  function start(c: Change) {
    setChange(c);
    setLastOps(c.ops);
  }

  let body;
  if (policies.state === "loading") body = <Loading />;
  else if (policies.state === "error" && policies.error)
    body = <ErrorState error={policies.error} onRetry={policies.reload} />;
  else if (!list || list.length === 0) body = <EmptyState title="No grants yet" />;
  else
    body = (
      <TableContainer>
        <Table data-hx-stack aria-label="Grants">
          <TableHead>
            <TableRow>
              <TableCell>Id</TableCell>
              <TableCell>Owner</TableCell>
              <TableCell>Enabled</TableCell>
              <TableCell>Policy</TableCell>
              <TableCell>Actions</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {list.map((p) => (
              <PolicyRow key={p.id} policy={p} onChange={start} />
            ))}
          </TableBody>
        </Table>
      </TableContainer>
    );

  return (
    <Page>
      <PageHeader
        title="Grants"
        actions={
          policies.state === "ready" && (
            <Button
              variant="contained"
              onClick={() => {
                setBuilding(true);
              }}
            >
              New grant
            </Button>
          )
        }
      />
      {building && (
        <GrantBuilder
          users={(users.data?.users ?? []).map(userOption)}
          groups={(groups.data?.groups ?? []).map(groupOption)}
          roles={(roles.data?.roles ?? []).map(roleOption)}
          suggestions={suggestions}
          onReview={(op) => {
            start({ title: "New grant", ops: [op] });
          }}
          onCancel={() => {
            setBuilding(false);
          }}
        />
      )}
      {body}
      {lastOps && (
        <ChangeFlow
          title={change?.title ?? "Change"}
          ops={lastOps}
          open={change !== null}
          onClose={() => {
            setChange(null);
          }}
          onApplied={() => {
            setBuilding(false);
            policies.reload();
          }}
        />
      )}
    </Page>
  );
}
