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
import { apiPost } from "../../../api/client";
import type {
  DefaultRolesResponse,
  RolesResponse,
  UserBody,
  UsersResponse,
} from "../../../api/generated/access";
import type { PortalSyncRequest, PortalSyncResult, PortalSyncStatus } from "../../../api/generated/portal";
import { useResource } from "../../../api/hooks";
import { EntityPicker, roleOption } from "../../../components/EntityPicker";
import { EmptyState } from "../../../components/PageStates";
import { Actions, Page, PageHeader, Row, RowList, Section } from "../../../hermes/HxLayout";
import {
  ConfirmDialog,
  FormDialog,
  Gate,
  SideDrawer,
  assignOp,
  errorText,
  removeOp,
  roleRef,
  useChange,
  useQueryParam,
  useToast,
  userRef,
} from "./kit";

type Ask = ReturnType<typeof useChange>["ask"];
type Toast = ReturnType<typeof useToast>["show"];
type StateFilter = "all" | UserBody["state"];

const when = (iso: string | null | undefined) => (iso ? new Date(iso).toLocaleString() : "never");
const label = (u: UserBody) => u.name || u.email;

function stateColor(state: UserBody["state"]) {
  return state === "active" ? "success" : state === "disabled" ? "error" : "default";
}

function syncText(r: PortalSyncResult): string {
  return `Entra sync: ${String(r.synced ?? 0)} synced, ${String(r.skipped?.length ?? 0)} skipped, ${String(r.failed?.length ?? 0)} failed.`;
}

async function runSync(emails: string[], show: Toast, done: () => void) {
  const body: PortalSyncRequest = { emails };
  const r = await apiPost<PortalSyncResult>("/admin/api/sync/entra", body);
  if (r.ok) {
    show({ severity: "success", text: syncText(r.data) });
    done();
  } else {
    show({ severity: "error", text: errorText(r) });
  }
}

function syncLine(status: PortalSyncStatus | undefined): string | null {
  if (!status) return null;
  if (status.last_ok_at) return `Last synced ${when(status.last_ok_at)}`;
  return status.admin_session ? "Not synced yet" : "Background sync runs while an admin is signed in";
}

function InviteDialog({
  onDone,
  onClose,
}: {
  onDone: (email: string, name: string) => void;
  onClose: () => void;
}) {
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  return (
    <FormDialog
      title="Invite a person"
      submit="Continue"
      disabled={!email.trim()}
      onSubmit={() => {
        onDone(email.trim(), name.trim());
      }}
      onClose={onClose}
    >
      <TextField
        label="Email"
        type="email"
        required
        value={email}
        onChange={(e) => {
          setEmail(e.target.value);
        }}
      />
      <TextField
        label="Name (optional)"
        value={name}
        onChange={(e) => {
          setName(e.target.value);
        }}
      />
    </FormDialog>
  );
}

function UserDrawer({
  user,
  roles,
  ask,
  show,
  reload,
  onClose,
}: {
  user: UserBody;
  roles: NonNullable<RolesResponse["roles"]>;
  ask: Ask;
  show: Toast;
  reload: () => void;
  onClose: () => void;
}) {
  const me = userRef(user.email);
  const held = user.roles ?? [];
  const [role, setRole] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const options = roles.filter((r) => !held.includes(r.id)).map(roleOption);
  return (
    <SideDrawer title={label(user)} onClose={onClose}>
      <Typography>
        {user.email} <Chip label={user.state} color={stateColor(user.state)} />
      </Typography>
      <Typography>Last seen: {when(user.last_seen)}</Typography>
      <Section title="Roles" count={held.length}>
        {held.length === 0 ? (
          <Typography>No roles.</Typography>
        ) : (
          <RowList label="Roles">
            {held.map((r) => (
              <Row
                key={r}
                primary={r}
                trail={
                  <Button
                    aria-label={`Remove role ${r}`}
                    onClick={() => {
                      ask(`Remove ${r} from ${user.email}`, [removeOp(me, roleRef(r))]);
                    }}
                  >
                    Remove
                  </Button>
                }
              />
            ))}
          </RowList>
        )}
        <Actions sx={{ alignItems: "flex-start" }}>
          <div style={{ flex: 1 }}>
            <EntityPicker
              label="Add role"
              options={options}
              value={role === null ? null : roleRef(role)}
              onChange={(ref) => {
                setRole(ref?.id ?? null);
              }}
            />
          </div>
          <Button
            variant="contained"
            color="primary"
            disabled={role === null}
            onClick={() => {
              if (role === null) return;
              ask(`Add ${user.email} to ${role}`, [assignOp(me, roleRef(role))]);
              setRole(null);
            }}
          >
            Add role
          </Button>
        </Actions>
      </Section>
      <Section title="Entra groups" count={(user.groups ?? []).length}>
        {(user.groups ?? []).length === 0 ? (
          <Typography>No Entra groups.</Typography>
        ) : (
          <RowList label="Entra groups">
            {(user.groups ?? []).map((g) => (
              <Row key={g} primary={g} />
            ))}
          </RowList>
        )}
      </Section>
      <Section title="Access">
        <Actions sx={{ justifyContent: "flex-start", flexWrap: "wrap" }}>
          {user.state === "disabled" ? (
            <Button
              variant="contained"
              color="primary"
              onClick={() => {
                ask(`Enable ${user.email}`, [{ op: "set_user_state", email: user.email, state: "active" }]);
              }}
            >
              Enable
            </Button>
          ) : (
            <Button
              color="error"
              onClick={() => {
                setConfirming(true);
              }}
            >
              Disable
            </Button>
          )}
          <Button
            onClick={() => {
              void runSync([user.email], show, reload);
            }}
          >
            Sync Entra groups
          </Button>
        </Actions>
      </Section>
      {confirming && (
        <ConfirmDialog
          title={`Disable ${user.email}?`}
          text="They are signed out of every app and lose all access until you enable them again."
          confirm="Disable"
          onConfirm={() => {
            setConfirming(false);
            ask(`Disable ${user.email}`, [{ op: "set_user_state", email: user.email, state: "disabled" }]);
          }}
          onClose={() => {
            setConfirming(false);
          }}
        />
      )}
    </SideDrawer>
  );
}

export default function UsersPage() {
  const users = useResource<UsersResponse>("/admin/api/users");
  const roles = useResource<RolesResponse>("/admin/api/roles");
  const defaults = useResource<DefaultRolesResponse>("/admin/api/default-roles");
  const status = useResource<PortalSyncStatus>("/admin/api/sync/status");
  const [open, setOpen] = useQueryParam("user");
  const [inviting, setInviting] = useState(false);
  const [query, setQuery] = useState("");
  const [state, setState] = useState<StateFilter>("all");
  const toast = useToast();
  const reload = () => {
    users.reload();
    status.reload();
  };
  const { ask, flow } = useChange(reload);
  const all = users.data?.users ?? [];
  const q = query.trim().toLowerCase();
  const shown = all.filter(
    (u) =>
      (state === "all" || u.state === state) &&
      (!q || `${u.email} ${u.name ?? ""}`.toLowerCase().includes(q)),
  );
  const current = open === null ? undefined : all.find((u) => u.email === open);
  const line = syncLine(status.data);
  return (
    <Page>
      <PageHeader
        title="Users"
        meta={line}
        actions={
          <Actions>
            <Button
              onClick={() => {
                void runSync([], toast.show, reload);
              }}
            >
              Sync all from Entra
            </Button>
            <Button
              variant="contained"
              color="primary"
              onClick={() => {
                setInviting(true);
              }}
            >
              Invite
            </Button>
          </Actions>
        }
      />
      <Gate resources={[users, roles, defaults]}>
        <Typography>Default roles: {(defaults.data?.roles ?? []).join(", ") || "none"}</Typography>
        <Section title="People" count={shown.length}>
          <Actions sx={{ justifyContent: "flex-start", flexWrap: "wrap" }}>
            <TextField
              label="Search users"
              type="search"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
              }}
            />
            <TextField
              select
              label="State"
              value={state}
              onChange={(e) => {
                setState(e.target.value as StateFilter);
              }}
              slotProps={{ select: { native: true } }}
            >
              <option value="all">All</option>
              <option value="active">Active</option>
              <option value="invited">Invited</option>
              <option value="disabled">Disabled</option>
            </TextField>
          </Actions>
          {shown.length === 0 ? (
            <EmptyState title={all.length === 0 ? "No users yet" : "No users match"}>
              {all.length === 0 ? "Invite someone to get started." : "Change the search or the state filter."}
            </EmptyState>
          ) : (
            <Table data-hx-stack aria-label="Users">
              <TableHead>
                <TableRow>
                  <TableCell>Email</TableCell>
                  <TableCell>Name</TableCell>
                  <TableCell>State</TableCell>
                  <TableCell>Roles</TableCell>
                  <TableCell>Groups</TableCell>
                  <TableCell>Last seen</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {shown.map((u) => (
                  <TableRow key={u.email}>
                    <TableCell data-label="Email">
                      <Button
                        aria-label={`Open ${u.email}`}
                        onClick={() => {
                          setOpen(u.email);
                        }}
                      >
                        {u.email}
                      </Button>
                    </TableCell>
                    <TableCell data-label="Name">{u.name ?? "—"}</TableCell>
                    <TableCell data-label="State">
                      <Chip label={u.state} color={stateColor(u.state)} />
                    </TableCell>
                    <TableCell data-label="Roles">{(u.roles ?? []).join(", ") || "—"}</TableCell>
                    <TableCell data-label="Groups">{(u.groups ?? []).join(", ") || "—"}</TableCell>
                    <TableCell data-label="Last seen">{when(u.last_seen)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </Section>
      </Gate>
      {open !== null &&
        users.state === "ready" &&
        roles.state === "ready" &&
        (current ? (
          <UserDrawer
            user={current}
            roles={roles.data?.roles ?? []}
            ask={ask}
            show={toast.show}
            reload={reload}
            onClose={() => {
              setOpen(null);
            }}
          />
        ) : (
          <SideDrawer
            title={open}
            onClose={() => {
              setOpen(null);
            }}
          >
            <Typography>This person is not in the list.</Typography>
          </SideDrawer>
        ))}
      {inviting && (
        <InviteDialog
          onClose={() => {
            setInviting(false);
          }}
          onDone={(email, name) => {
            setInviting(false);
            ask(`Invite ${email}`, [{ op: "provision_user", email, ...(name ? { name } : {}) }]);
          }}
        />
      )}
      {flow}
      {toast.node}
    </Page>
  );
}
