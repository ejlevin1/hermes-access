// Links: the portal's app links. Admin links can be created, edited and removed; app-owned ones are locked.
// Every write is an op through ChangeFlow, then the list reloads.
import DeleteOutlined from "@mui/icons-material/DeleteOutlined";
import EditOutlined from "@mui/icons-material/EditOutlined";
import {
  Button,
  IconButton,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
} from "@mui/material";
import { useMemo, useState } from "react";
import type { LinksResponse, RolesResponse, StoredLinkBody } from "../../../api/generated/access";
import { useResource } from "../../../api/hooks";
import { ChangeFlow, type ChangeOps } from "../../../components/ChangeFlow";
import { LockedAction, OwnerChip } from "../../../components/OwnerChip";
import { EmptyState, ErrorState, Loading } from "../../../components/PageStates";
import { Page, PageHeader } from "../../../hermes/HxLayout";
import { LinkForm } from "./LinkForm";
import { draftFromLink, type LinkDraft } from "./link";

interface Change {
  title: string;
  ops: ChangeOps;
}

const NEW_LINK: LinkDraft = {
  id: "",
  title: "",
  url: "",
  description: "",
  icon: "",
  position: "0",
  roles: [],
};

function LinkRow({
  link,
  onEdit,
  onDelete,
}: {
  link: StoredLinkBody;
  onEdit: () => void;
  onDelete: () => void;
}) {
  const roles = link.roles ?? [];
  return (
    <TableRow>
      <TableCell data-label="Position" className="hx-num">
        {link.position ?? 0}
      </TableCell>
      <TableCell data-label="Title">{link.title}</TableCell>
      <TableCell data-label="URL">{link.url}</TableCell>
      <TableCell data-label="Roles">{roles.length === 0 ? "Everyone" : roles.join(", ")}</TableCell>
      <TableCell data-label="Owner">
        <OwnerChip owner={link.owner} />
      </TableCell>
      <TableCell data-label="Actions">
        <LockedAction owner={link.owner}>
          <IconButton aria-label={`Edit ${link.title}`} onClick={onEdit}>
            <EditOutlined />
          </IconButton>
        </LockedAction>
        <LockedAction owner={link.owner}>
          <IconButton aria-label={`Delete ${link.title}`} onClick={onDelete}>
            <DeleteOutlined />
          </IconButton>
        </LockedAction>
      </TableCell>
    </TableRow>
  );
}

export default function LinksPage() {
  const links = useResource<LinksResponse>("/admin/api/links");
  const roles = useResource<RolesResponse>("/admin/api/roles");
  const [form, setForm] = useState<{ initial: LinkDraft; editing: boolean } | null>(null);
  const [change, setChange] = useState<Change | null>(null);
  const [lastOps, setLastOps] = useState<ChangeOps | null>(null);

  const list = useMemo(
    () => [...(links.data?.links ?? [])].sort((a, b) => (a.position ?? 0) - (b.position ?? 0)),
    [links.data],
  );
  const roleIds = (roles.data?.roles ?? []).map((r) => r.id);

  function start(c: Change) {
    setChange(c);
    setLastOps(c.ops);
  }

  let body;
  if (links.state === "loading") body = <Loading />;
  else if (links.state === "error" && links.error)
    body = <ErrorState error={links.error} onRetry={links.reload} />;
  else if (list.length === 0) body = <EmptyState title="No links yet" />;
  else
    body = (
      <TableContainer>
        <Table data-hx-stack aria-label="Links">
          <TableHead>
            <TableRow>
              <TableCell>Position</TableCell>
              <TableCell>Title</TableCell>
              <TableCell>URL</TableCell>
              <TableCell>Roles</TableCell>
              <TableCell>Owner</TableCell>
              <TableCell>Actions</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {list.map((l) => (
              <LinkRow
                key={l.id}
                link={l}
                onEdit={() => {
                  setForm({ initial: draftFromLink(l), editing: true });
                }}
                onDelete={() => {
                  start({ title: `Delete ${l.title}`, ops: [{ op: "remove_link", id: l.id }] });
                }}
              />
            ))}
          </TableBody>
        </Table>
      </TableContainer>
    );

  return (
    <Page>
      <PageHeader
        title="Links"
        actions={
          links.state === "ready" && (
            <Button
              variant="contained"
              onClick={() => {
                setForm({ initial: NEW_LINK, editing: false });
              }}
            >
              New link
            </Button>
          )
        }
      />
      {form && (
        <LinkForm
          // A fresh form per target link.
          key={form.initial.id || "new"}
          initial={form.initial}
          editing={form.editing}
          roleIds={roleIds}
          onReview={(op) => {
            start({ title: form.editing ? `Edit ${op.link.title}` : `New link ${op.link.title}`, ops: [op] });
          }}
          onCancel={() => {
            setForm(null);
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
            setForm(null);
            links.reload();
          }}
        />
      )}
    </Page>
  );
}
