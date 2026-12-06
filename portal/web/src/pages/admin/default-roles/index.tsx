import { Button, Typography } from "@mui/material";
import { useState } from "react";
import type { DefaultRolesResponse, RolesResponse, UsersResponse } from "../../../api/generated/access";
import { useResource } from "../../../api/hooks";
import { EntityPicker, roleOption } from "../../../components/EntityPicker";
import { Actions, Page, PageHeader, Row, RowList, Section, Surface } from "../../../hermes/HxLayout";
import { ConfirmDialog, Gate, useChange } from "../users/kit";

function Editor({
  saved,
  roles,
  activeUsers,
  reload,
}: {
  saved: string[];
  roles: RolesResponse["roles"];
  activeUsers: number;
  reload: () => void;
}) {
  const [draft, setDraft] = useState(saved);
  const [confirming, setConfirming] = useState(false);
  const { ask, flow } = useChange(reload);
  const options = (roles ?? []).filter((r) => !draft.includes(r.id)).map(roleOption);
  const dirty = draft.join("\n") !== saved.join("\n");
  return (
    <>
      <Section
        title="Default roles"
        count={draft.length}
        actions={
          <Actions>
            <Button
              variant="contained"
              color="primary"
              disabled={!dirty}
              onClick={() => {
                ask("Save default roles", [{ op: "set_default_roles", roles: draft }]);
              }}
            >
              Save
            </Button>
            <Button
              onClick={() => {
                setConfirming(true);
              }}
            >
              Apply to all users
            </Button>
          </Actions>
        }
      >
        <Surface pad>
          <Typography>
            Added once when a person first signs in; changing this list does not change existing people.
          </Typography>
          {draft.length === 0 ? (
            <Typography>No default roles.</Typography>
          ) : (
            <RowList label="Default roles">
              {draft.map((id) => (
                <Row
                  key={id}
                  primary={id}
                  trail={
                    <Button
                      onClick={() => {
                        setDraft(draft.filter((d) => d !== id));
                      }}
                    >
                      Remove {id}
                    </Button>
                  }
                />
              ))}
            </RowList>
          )}
          <EntityPicker
            label="Add a role"
            options={options}
            value={null}
            onChange={(ref) => {
              if (ref) setDraft([...draft, ref.id]);
            }}
          />
        </Surface>
      </Section>
      {confirming && (
        <ConfirmDialog
          title="Apply default roles to all users?"
          text={`This gives the default roles (${saved.join(", ") || "none"}) to ${String(activeUsers)} ${activeUsers === 1 ? "user" : "users"} who are not disabled.`}
          confirm="Continue"
          onConfirm={() => {
            setConfirming(false);
            ask("Apply default roles to all users", [{ op: "apply_default_roles_to_all" }]);
          }}
          onClose={() => {
            setConfirming(false);
          }}
        />
      )}
      {flow}
    </>
  );
}

export default function DefaultRolesPage() {
  const defaults = useResource<DefaultRolesResponse>("/admin/api/default-roles");
  const roles = useResource<RolesResponse>("/admin/api/roles");
  const users = useResource<UsersResponse>("/admin/api/users");
  const reload = () => {
    defaults.reload();
    users.reload();
  };
  const saved = defaults.data?.roles ?? [];
  const active = (users.data?.users ?? []).filter((u) => u.state !== "disabled").length;
  return (
    <Page narrow>
      <PageHeader title="Default roles" />
      <Gate resources={[defaults, roles, users]}>
        <Editor
          key={`${String(defaults.data?.generation)} ${saved.join(",")}`}
          saved={saved}
          roles={roles.data?.roles}
          activeUsers={active}
          reload={reload}
        />
      </Gate>
    </Page>
  );
}
