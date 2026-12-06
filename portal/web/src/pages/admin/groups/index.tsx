import {
  Button,
  Chip,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableRow,
  TextField,
  Typography,
} from "@mui/material";
import { useState } from "react";
import type { GroupBody, GroupsResponse, RolesResponse } from "../../../api/generated/access";
import { useResource } from "../../../api/hooks";
import { EntityPicker, roleOption } from "../../../components/EntityPicker";
import { OwnerChip } from "../../../components/OwnerChip";
import { EmptyState } from "../../../components/PageStates";
import { Actions, Page, PageHeader, Section } from "../../../hermes/HxLayout";
import { FormDialog, Gate, assignOp, groupRef, removeOp, roleRef, useChange } from "../users/kit";

type Dialog = { kind: "map"; group: GroupBody } | { kind: "new" } | null;

const groupName = (g: GroupBody) => g.name ?? g.id;

function MapDialog({
  group,
  roles,
  onDone,
  onClose,
}: {
  group: GroupBody;
  roles: NonNullable<RolesResponse["roles"]>;
  onDone: (roleId: string) => void;
  onClose: () => void;
}) {
  const [role, setRole] = useState<string | null>(null);
  const options = roles.filter((r) => !(group.parents ?? []).includes(r.id)).map(roleOption);
  return (
    <FormDialog
      title={`Map ${groupName(group)} to a role`}
      submit="Continue"
      disabled={role === null}
      onSubmit={() => {
        if (role !== null) onDone(role);
      }}
      onClose={onClose}
    >
      <EntityPicker
        label="Role"
        required
        options={options}
        value={role === null ? null : roleRef(role)}
        onChange={(ref) => {
          setRole(ref?.id ?? null);
        }}
      />
    </FormDialog>
  );
}

function NewGroupDialog({ onDone, onClose }: { onDone: (name: string) => void; onClose: () => void }) {
  const [name, setName] = useState("");
  return (
    <FormDialog
      title="New local group"
      submit="Continue"
      disabled={!name.trim()}
      onSubmit={() => {
        onDone(name.trim());
      }}
      onClose={onClose}
    >
      <TextField
        label="Group name"
        required
        value={name}
        onChange={(e) => {
          setName(e.target.value);
        }}
      />
    </FormDialog>
  );
}

export default function GroupsPage() {
  const groups = useResource<GroupsResponse>("/admin/api/groups");
  const roles = useResource<RolesResponse>("/admin/api/roles");
  const [dialog, setDialog] = useState<Dialog>(null);
  const { ask, flow } = useChange(groups.reload);
  const list = groups.data?.groups ?? [];
  return (
    <Page>
      <PageHeader
        title="Groups"
        actions={
          <Actions>
            <Button
              variant="contained"
              color="primary"
              onClick={() => {
                setDialog({ kind: "new" });
              }}
            >
              New local group
            </Button>
          </Actions>
        }
      />
      <Gate resources={[groups, roles]}>
        <Section title="All groups" count={list.length}>
          {list.length === 0 ? (
            <EmptyState title="No groups yet">
              Entra groups appear after a sync; create local groups here.
            </EmptyState>
          ) : (
            <Table data-hx-stack aria-label="Groups">
              <TableHead>
                <TableRow>
                  <TableCell>Name</TableCell>
                  <TableCell>Kind</TableCell>
                  <TableCell>Entra id</TableCell>
                  <TableCell>Mapped roles</TableCell>
                  <TableCell>Owner</TableCell>
                  <TableCell>Actions</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {list.map((g) => (
                  <TableRow key={g.id}>
                    <TableCell data-label="Name">{groupName(g)}</TableCell>
                    <TableCell data-label="Kind">
                      <Chip label={g.kind} />
                    </TableCell>
                    <TableCell data-label="Entra id">{g.kind === "entra" ? g.id : "—"}</TableCell>
                    <TableCell data-label="Mapped roles">
                      {(g.parents ?? []).length === 0 && <Typography component="span">None</Typography>}
                      {(g.parents ?? []).map((r) => (
                        <Button
                          key={r}
                          aria-label={`Unmap ${r} from ${groupName(g)}`}
                          onClick={() => {
                            ask(`Unmap ${groupName(g)} from ${r}`, [removeOp(groupRef(g.id), roleRef(r))]);
                          }}
                        >
                          {r} ✕
                        </Button>
                      ))}
                    </TableCell>
                    <TableCell data-label="Owner">
                      <OwnerChip owner={g.owner} />
                    </TableCell>
                    <TableCell data-label="Actions">
                      <Button
                        aria-label={`Map ${groupName(g)} to a role`}
                        onClick={() => {
                          setDialog({ kind: "map", group: g });
                        }}
                      >
                        Map to role
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </Section>
      </Gate>
      {dialog?.kind === "map" && (
        <MapDialog
          group={dialog.group}
          roles={roles.data?.roles ?? []}
          onClose={() => {
            setDialog(null);
          }}
          onDone={(roleId) => {
            const g = dialog.group;
            setDialog(null);
            ask(`Map ${groupName(g)} to ${roleId}`, [assignOp(groupRef(g.id), roleRef(roleId))]);
          }}
        />
      )}
      {dialog?.kind === "new" && (
        <NewGroupDialog
          onClose={() => {
            setDialog(null);
          }}
          onDone={(name) => {
            setDialog(null);
            ask(`Create local group ${name}`, [
              { op: "upsert_entity", entity: groupRef(`local:${name}`), attrs: { kind: "local", name } },
            ]);
          }}
        />
      )}
      {flow}
    </Page>
  );
}
