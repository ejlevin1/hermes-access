// EntityPicker -- type-ahead picker for one entity (user, role, group, profile, board) -> EntityRefBody.
//   <EntityPicker label="Member" options={users.map(userOption)} value={ref} onChange={setRef} />
import { Autocomplete, Box, TextField } from "@mui/material";
import type { EntityRefBody, GroupBody, RoleBody, UserBody } from "../api/generated/access";

export interface EntityOption {
  ref: EntityRefBody;
  label: string;
  /** Quiet second line (email, id). */
  secondary?: string;
}

/** "Hermes::Role" -> "Role". */
export function typeName(type: string): string {
  return type.replace(/^Hermes::/, "");
}

/** A ref as text: "Role household". */
export function entityLabel(ref: EntityRefBody): string {
  return `${typeName(ref.type)} ${ref.id}`;
}

export function entityKey(ref: EntityRefBody): string {
  return `${ref.type}::${ref.id}`;
}

export function userOption(u: UserBody): EntityOption {
  return { ref: { type: "Hermes::User", id: u.email }, label: u.name ?? u.email, secondary: u.email };
}
export function roleOption(r: RoleBody): EntityOption {
  return { ref: { type: "Hermes::Role", id: r.id }, label: r.id, secondary: r.description || undefined };
}
export function groupOption(g: GroupBody): EntityOption {
  return { ref: { type: "Hermes::Group", id: g.id }, label: g.name ?? g.id, secondary: g.id };
}

export interface EntityPickerProps {
  label: string;
  options: EntityOption[];
  value: EntityRefBody | null;
  onChange: (value: EntityRefBody | null) => void;
  required?: boolean;
  disabled?: boolean;
  helperText?: string;
  error?: boolean;
}

export function EntityPicker({
  label,
  options,
  value,
  onChange,
  required,
  disabled,
  helperText,
  error,
}: EntityPickerProps) {
  const selected = value
    ? (options.find((o) => entityKey(o.ref) === entityKey(value)) ?? {
        ref: value,
        label: entityLabel(value),
      })
    : null;
  return (
    <Autocomplete<EntityOption>
      options={options}
      value={selected}
      disabled={disabled}
      onChange={(_, option) => {
        onChange(option?.ref ?? null);
      }}
      getOptionLabel={(o) => o.label}
      getOptionKey={(o) => entityKey(o.ref)}
      isOptionEqualToValue={(o, v) => entityKey(o.ref) === entityKey(v.ref)}
      filterOptions={(opts, state) => {
        const q = state.inputValue.trim().toLowerCase();
        if (!q) return opts;
        return opts.filter((o) => `${o.label} ${o.secondary ?? ""} ${o.ref.id}`.toLowerCase().includes(q));
      }}
      renderOption={({ key, ...props }, o) => (
        <Box
          component="li"
          key={key}
          {...props}
          sx={(t) => ({ display: "flex", gap: `${String(t.hx.d.space.xs)}px` })}
        >
          <span>{o.label}</span>
          {o.secondary && o.secondary !== o.label && (
            <Box component="span" sx={(t) => ({ color: t.hx.r.quiet, fontSize: t.hx.d.font.s })}>
              {o.secondary}
            </Box>
          )}
          <Box component="span" sx={(t) => ({ ml: "auto", color: t.hx.r.quiet, fontSize: t.hx.d.font.s })}>
            {typeName(o.ref.type)}
          </Box>
        </Box>
      )}
      renderInput={(params) => (
        <TextField {...params} label={label} required={required} helperText={helperText} error={error} />
      )}
    />
  );
}
