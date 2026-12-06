// "New grant" builder: effect, principal, action, resource -> a live plain-words summary -> GrantPolicyOp.
import {
  Autocomplete,
  Box,
  Button,
  Stack,
  TextField,
  ToggleButton,
  ToggleButtonGroup,
  Typography,
} from "@mui/material";
import { useState } from "react";
import type { EntityRefBody, GrantPolicyOp } from "../../../api/generated/access";
import { EntityPicker, type EntityOption } from "../../../components/EntityPicker";
import { Surface } from "../../../hermes/HxLayout";
import { buildGrantOp, summarize, type GrantDraft } from "./grant";

type PrincipalKind = "Hermes::User" | "Hermes::Group" | "Hermes::Role";

export interface GrantBuilderProps {
  users: EntityOption[];
  groups: EntityOption[];
  roles: EntityOption[];
  /** Action ids found in the existing policy texts. */
  suggestions: string[];
  onReview: (op: GrantPolicyOp) => void;
  onCancel: () => void;
}

const EMPTY: GrantDraft = {
  effect: "permit",
  principal: null,
  action: "",
  resourceType: "Hermes::Profile",
  resourceId: "",
  policyId: "",
};

/** A segmented control over a small closed set. */
function Segmented<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: readonly { value: T; label: string }[];
  onChange: (v: T) => void;
}) {
  return (
    <ToggleButtonGroup
      exclusive
      aria-label={label}
      value={value}
      onChange={(_, v: T | null) => {
        if (v !== null) onChange(v);
      }}
    >
      {options.map((o) => (
        <ToggleButton key={o.value} value={o.value}>
          {o.label}
        </ToggleButton>
      ))}
    </ToggleButtonGroup>
  );
}

export function GrantBuilder({ users, groups, roles, suggestions, onReview, onCancel }: GrantBuilderProps) {
  const [draft, setDraft] = useState<GrantDraft>(EMPTY);
  const [kind, setKind] = useState<PrincipalKind>("Hermes::Role");
  const set = (patch: Partial<GrantDraft>) => {
    setDraft((d) => ({ ...d, ...patch }));
  };
  const options = kind === "Hermes::User" ? users : kind === "Hermes::Group" ? groups : roles;
  const op = buildGrantOp(draft);

  return (
    <Surface pad>
      <Stack
        component="form"
        spacing={2}
        aria-label="New grant"
        onSubmit={(e) => {
          e.preventDefault();
          if (op) onReview(op);
        }}
      >
        <Segmented
          label="Effect"
          value={draft.effect}
          options={[
            { value: "permit", label: "Permit" },
            { value: "forbid", label: "Forbid" },
          ]}
          onChange={(effect) => {
            set({ effect });
          }}
        />
        <Segmented
          label="Principal type"
          value={kind}
          options={[
            { value: "Hermes::User", label: "User" },
            { value: "Hermes::Group", label: "Group" },
            { value: "Hermes::Role", label: "Role" },
          ]}
          onChange={(k) => {
            setKind(k);
            set({ principal: null });
          }}
        />
        <EntityPicker
          label="Principal"
          options={options}
          value={draft.principal}
          onChange={(principal: EntityRefBody | null) => {
            set({ principal });
          }}
          required
        />
        <Autocomplete
          freeSolo
          options={suggestions}
          inputValue={draft.action}
          onInputChange={(_, action) => {
            set({ action });
          }}
          renderInput={(params) => (
            <TextField {...params} label="Action" required helperText="For example: chat" />
          )}
        />
        <Segmented
          label="Resource type"
          value={draft.resourceType}
          options={[
            { value: "Hermes::Profile", label: "Profile" },
            { value: "Hermes::Board", label: "Board" },
          ]}
          onChange={(resourceType) => {
            set({ resourceType });
          }}
        />
        <TextField
          label="Resource id"
          value={draft.resourceId}
          onChange={(e) => {
            set({ resourceId: e.target.value });
          }}
          placeholder="any"
          helperText="Leave empty for any resource of this type."
        />
        <TextField
          label="Policy id (optional)"
          value={draft.policyId}
          onChange={(e) => {
            set({ policyId: e.target.value });
          }}
          helperText="Leave empty to let the server choose."
        />
        <Box>
          <Typography variant="overline" component="div">
            Summary
          </Typography>
          <Typography aria-live="polite">{summarize(draft)}</Typography>
        </Box>
        <Stack direction="row" spacing={1}>
          <Button type="submit" variant="contained" disabled={op === null}>
            Review grant
          </Button>
          <Button onClick={onCancel}>Cancel</Button>
        </Stack>
      </Stack>
    </Surface>
  );
}
