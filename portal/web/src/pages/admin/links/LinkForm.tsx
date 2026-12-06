// The link form (new or edit): validates http(s) addresses, then hands the UpsertLinkOp to ChangeFlow.
import { Autocomplete, Button, Chip, Stack, TextField } from "@mui/material";
import { useState } from "react";
import type { UpsertLinkOp } from "../../../api/generated/access";
import { Surface } from "../../../hermes/HxLayout";
import { buildLinkOp, type LinkDraft, type LinkErrors } from "./link";

export interface LinkFormProps {
  initial: LinkDraft;
  /** Editing keeps the id fixed. */
  editing: boolean;
  roleIds: string[];
  onReview: (op: UpsertLinkOp) => void;
  onCancel: () => void;
}

export function LinkForm({ initial, editing, roleIds, onReview, onCancel }: LinkFormProps) {
  const [draft, setDraft] = useState<LinkDraft>(initial);
  const [errors, setErrors] = useState<LinkErrors>({});
  const set = (patch: Partial<LinkDraft>) => {
    setDraft((d) => ({ ...d, ...patch }));
  };
  const field = (key: keyof LinkErrors) => ({
    error: errors[key] !== undefined,
    helperText: errors[key],
  });

  return (
    <Surface pad>
      <Stack
        component="form"
        noValidate
        spacing={2}
        aria-label={editing ? "Edit link" : "New link"}
        onSubmit={(e) => {
          e.preventDefault();
          const r = buildLinkOp(draft);
          setErrors(r.errors);
          if (r.op) onReview(r.op);
        }}
      >
        <TextField
          label="Id"
          required
          disabled={editing}
          value={draft.id}
          onChange={(e) => {
            set({ id: e.target.value });
          }}
          {...field("id")}
        />
        <TextField
          label="Title"
          required
          value={draft.title}
          onChange={(e) => {
            set({ title: e.target.value });
          }}
          {...field("title")}
        />
        <TextField
          label="URL"
          required
          type="url"
          value={draft.url}
          onChange={(e) => {
            set({ url: e.target.value });
          }}
          {...field("url")}
        />
        <TextField
          label="Description"
          value={draft.description}
          onChange={(e) => {
            set({ description: e.target.value });
          }}
        />
        <TextField
          label="Icon URL"
          type="url"
          value={draft.icon}
          onChange={(e) => {
            set({ icon: e.target.value });
          }}
          {...field("icon")}
        />
        <TextField
          label="Position"
          type="number"
          value={draft.position}
          onChange={(e) => {
            set({ position: e.target.value });
          }}
          {...field("position")}
        />
        <Autocomplete
          multiple
          options={roleIds}
          value={draft.roles}
          onChange={(_, roles) => {
            set({ roles });
          }}
          renderValue={(values, getItemProps) =>
            values.map((v, i) => {
              const { key, ...props } = getItemProps({ index: i });
              return <Chip key={key} label={v} {...props} />;
            })
          }
          renderInput={(params) => (
            <TextField {...params} label="Roles" helperText="Leave empty to show the link to everyone." />
          )}
        />
        <Stack direction="row" spacing={1}>
          <Button type="submit" variant="contained">
            Review link
          </Button>
          <Button onClick={onCancel}>Cancel</Button>
        </Stack>
      </Stack>
    </Surface>
  );
}
