import {
  Button,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableRow,
  TextField,
  Typography,
} from "@mui/material";
import { useState } from "react";
import type {
  EntityRefBody,
  GroupsResponse,
  RoleBody,
  RolesResponse,
  UsersResponse,
} from "../../../api/generated/access";
import { useResource } from "../../../api/hooks";
import {
  EntityPicker,
  entityKey,
  groupOption,
  roleOption,
  userOption,
  type EntityOption,
} from "../../../components/EntityPicker";
import { LockedAction, OwnerChip, ownership } from "../../../components/OwnerChip";
import { EmptyState } from "../../../components/PageStates";
import { Actions, Page, PageHeader, RowList, Row, Section } from "../../../hermes/HxLayout";
import {
  FormDialog,
  Gate,
  SideDrawer,
  assignOp,
  groupRef,
  removeOp,
  roleRef,
  useChange,
  useQueryParam,
  userRef,
} from "../users/kit";

type Ask = ReturnType<typeof useChange>["ask"];
type Dialog = { kind: "new" } | { kind: "edit"; role: RoleBody } | null;

function RoleDialog({
  role,
  onDone,
  onClose,
}: {
  role: RoleBody | null;
  onDone: (id: string, description: string) => void;
  onClose: () => void;
}) {
  const [id, setId] = useState(role?.id ?? "");
  const [description, setDescription] = useState(role?.description ?? "");
  return (
    <FormDialog
      title={role ? `Edit ${role.id}` : "New role"}
      submit="Continue"
      disabled={!id.trim()}
      onSubmit={() => {
        onDone(id.trim(), description.trim());
      }}
      onClose={onClose}
    >
      {!role && (
        <TextField
          label="Role id"
          required
          value={id}
          onChange={(e) => {
            setId(e.target.value);
          }}
        />
      )}
      <TextField
        label="Description"
        value={description}
        onChange={(e) => {
          setDescription(e.target.value);
        }}
      />
    </FormDialog>
  );
}

function AddPicker({
  label,
  submit,
  options,
  onAdd,
  disabled,
  helperText,
}: {
  label: string;
  submit: string;
  options: EntityOption[];
  onAdd: (ref: EntityRefBody) => void;
  disabled?: boolean;
  helperText?: string;
}) {
  const [value, setValue] = useState<EntityRefBody | null>(null);
  return (
    <Actions sx={{ alignItems: "flex-start" }}>
      <div style={{ flex: 1 }}>
        <EntityPicker
          label={label}
          options={options}
          value={value}
          onChange={setValue}
          disabled={disabled}
          helperText={helperText}
        />
      </div>
      <Button
        variant="contained"
        color="primary"
        disabled={disabled || value === null}
        onClick={() => {
          if (value) {
            onAdd(value);
            setValue(null);
          }
        }}
      >
        {submit}
      </Button>
    </Actions>
  );
}

function RoleDrawer({
  role,
  users,
  groups,
  roles,
  ask,
  onClose,
}: {
  role: RoleBody;
  users: NonNullable<UsersResponse["users"]>;
  groups: NonNullable<GroupsResponse["groups"]>;
  roles: NonNullable<RolesResponse["roles"]>;
  ask: Ask;
  onClose: () => void;
}) {
  const me = roleRef(role.id);
  const memberUsers = users.filter((u) => (u.roles ?? []).includes(role.id));
  const memberGroups = groups.filter((g) => (g.parents ?? []).includes(role.id));
  const parents = role.parents ?? [];
  const taken = new Set([
    ...memberUsers.map((u) => entityKey(userRef(u.email))),
    ...memberGroups.map((g) => entityKey(groupRef(g.id))),
  ]);
  const memberOptions = [...users.map(userOption), ...groups.map(groupOption)].filter(
    (o) => !taken.has(entityKey(o.ref)),
  );
  const parentOptions = roles.filter((r) => r.id !== role.id && !parents.includes(r.id)).map(roleOption);
  const locked = ownership(role.owner).locked;
  return (
    <SideDrawer title={role.id} onClose={onClose}>
      <Typography>{role.description || "No description."}</Typography>
      <OwnerChip owner={role.owner} />
      <Section title="Members" count={memberUsers.length + memberGroups.length}>
        {memberUsers.length + memberGroups.length === 0 ? (
          <Typography>No members.</Typography>
        ) : (
          <RowList label="Members">
            {memberUsers.map((u) => (
              <Row
                key={`u${u.email}`}
                primary={u.email}
                meta="User"
                trail={
                  <Button
                    aria-label={`Remove ${u.email} from ${role.id}`}
                    onClick={() => {
                      ask(`Remove ${u.email} from ${role.id}`, [removeOp(userRef(u.email), me)]);
                    }}
                  >
                    Remove
                  </Button>
                }
              />
            ))}
            {memberGroups.map((g) => (
              <Row
                key={`g${g.id}`}
                primary={g.name ?? g.id}
                meta="Group"
                trail={
                  <Button
                    aria-label={`Remove ${g.name ?? g.id} from ${role.id}`}
                    onClick={() => {
                      ask(`Remove ${g.name ?? g.id} from ${role.id}`, [removeOp(groupRef(g.id), me)]);
                    }}
                  >
                    Remove
                  </Button>
                }
              />
            ))}
          </RowList>
        )}
        <AddPicker
          label="Add member"
          submit="Add member"
          options={memberOptions}
          onAdd={(ref) => {
            ask(`Add ${ref.id} to ${role.id}`, [assignOp(ref, me)]);
          }}
        />
      </Section>
      <Section title="Parent roles" count={parents.length}>
        {parents.length === 0 ? (
          <Typography>No parent roles.</Typography>
        ) : (
          <RowList label="Parent roles">
            {parents.map((p) => (
              <Row
                key={p}
                primary={p}
                trail={
                  <LockedAction owner={role.owner}>
                    <Button
                      aria-label={`Remove parent ${p}`}
                      onClick={() => {
                        ask(`Remove ${role.id} from ${p}`, [removeOp(me, roleRef(p))]);
                      }}
                    >
                      Remove
                    </Button>
                  </LockedAction>
                }
              />
            ))}
          </RowList>
        )}
        <AddPicker
          label="Add parent role"
          submit="Add parent"
          options={parentOptions}
          disabled={locked}
          helperText="A role that is already below this one cannot be its parent; the check shows a cycle before you apply."
          onAdd={(ref) => {
            ask(`Make ${role.id} part of ${ref.id}`, [assignOp(me, ref)]);
          }}
        />
      </Section>
    </SideDrawer>
  );
}

export default function RolesPage() {
  const roles = useResource<RolesResponse>("/admin/api/roles");
  const users = useResource<UsersResponse>("/admin/api/users");
  const groups = useResource<GroupsResponse>("/admin/api/groups");
  const [open, setOpen] = useQueryParam("role");
  const [dialog, setDialog] = useState<Dialog>(null);
  const reload = () => {
    roles.reload();
    users.reload();
    groups.reload();
  };
  const { ask, flow } = useChange(reload);
  const list = roles.data?.roles ?? [];
  const current = open === null ? undefined : list.find((r) => r.id === open);
  return (
    <Page>
      <PageHeader
        title="Roles"
        actions={
          <Actions>
            <Button
              variant="contained"
              color="primary"
              onClick={() => {
                setDialog({ kind: "new" });
              }}
            >
              New role
            </Button>
          </Actions>
        }
      />
      <Gate resources={[roles, users, groups]}>
        <Section title="All roles" count={list.length}>
          {list.length === 0 ? (
            <EmptyState title="No roles yet">Create a role to start granting access.</EmptyState>
          ) : (
            <Table data-hx-stack aria-label="Roles">
              <TableHead>
                <TableRow>
                  <TableCell>Role</TableCell>
                  <TableCell>Description</TableCell>
                  <TableCell>Parents</TableCell>
                  <TableCell>Owner</TableCell>
                  <TableCell>Actions</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {list.map((r) => (
                  <TableRow key={r.id}>
                    <TableCell data-label="Role">
                      <Button
                        aria-label={`Open ${r.id}`}
                        onClick={() => {
                          setOpen(r.id);
                        }}
                      >
                        {r.id}
                      </Button>
                    </TableCell>
                    <TableCell data-label="Description">{r.description}</TableCell>
                    <TableCell data-label="Parents">{(r.parents ?? []).join(", ") || "—"}</TableCell>
                    <TableCell data-label="Owner">
                      <OwnerChip owner={r.owner} />
                    </TableCell>
                    <TableCell data-label="Actions">
                      <LockedAction owner={r.owner}>
                        <Button
                          aria-label={`Edit ${r.id}`}
                          onClick={() => {
                            setDialog({ kind: "edit", role: r });
                          }}
                        >
                          Edit
                        </Button>
                      </LockedAction>
                      <LockedAction owner={r.owner}>
                        <Button
                          color="error"
                          aria-label={`Delete ${r.id}`}
                          onClick={() => {
                            ask(`Delete role ${r.id}`, [{ op: "remove_entity", entity: roleRef(r.id) }]);
                          }}
                        >
                          Delete
                        </Button>
                      </LockedAction>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </Section>
      </Gate>
      {open !== null && roles.state === "ready" && (
        <>
          {current ? (
            <RoleDrawer
              role={current}
              users={users.data?.users ?? []}
              groups={groups.data?.groups ?? []}
              roles={list}
              ask={ask}
              onClose={() => {
                setOpen(null);
              }}
            />
          ) : (
            <SideDrawerMissing
              id={open}
              onClose={() => {
                setOpen(null);
              }}
            />
          )}
        </>
      )}
      {dialog && (
        <RoleDialog
          role={dialog.kind === "edit" ? dialog.role : null}
          onClose={() => {
            setDialog(null);
          }}
          onDone={(id, description) => {
            setDialog(null);
            ask(dialog.kind === "edit" ? `Edit role ${id}` : `Create role ${id}`, [
              { op: "upsert_entity", entity: roleRef(id), attrs: { description } },
            ]);
          }}
        />
      )}
      {flow}
    </Page>
  );
}

function SideDrawerMissing({ id, onClose }: { id: string; onClose: () => void }) {
  return (
    <SideDrawer title={id} onClose={onClose}>
      <Typography>This role does not exist.</Typography>
    </SideDrawer>
  );
}
