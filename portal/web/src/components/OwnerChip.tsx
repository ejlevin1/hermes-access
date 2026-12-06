// Ownership in the UI: `admin` objects are editable here; `app:<name>` (manifest) and `sync:<name>` (Entra sync)
// objects are owned elsewhere, so their actions are disabled with an "owned by <name>" tooltip.
import LockOutlined from "@mui/icons-material/LockOutlined";
import { Box, Chip, Tooltip } from "@mui/material";
import { cloneElement, type ReactElement } from "react";

export interface Ownership {
  locked: boolean;
  /** Display name of the owner: "admin", "example-app", "entra sync". */
  name: string;
  /** "owned by <name>" when locked, else null. */
  reason: string | null;
}

export function ownership(owner: string | null | undefined): Ownership {
  if (!owner || owner === "admin") return { locked: false, name: "admin", reason: null };
  const [kind, ...rest] = owner.split(":");
  const tail = rest.join(":");
  const name = kind === "app" && tail ? tail : kind === "sync" && tail ? `${tail} sync` : owner;
  return { locked: true, name, reason: `owned by ${name}` };
}

/** The owner as a chip: "admin", or a lock + "owned by <name>". */
export function OwnerChip({ owner }: { owner: string | null | undefined }) {
  const o = ownership(owner);
  if (!o.locked) return <Chip label="admin" variant="outlined" />;
  return <Chip icon={<LockOutlined />} label={o.reason} color="warning" />;
}

/** Wraps one action (a Button/IconButton): disabled with the "owned by <name>" tooltip when locked. */
export function LockedAction({
  owner,
  children,
}: {
  owner: string | null | undefined;
  children: ReactElement<{ disabled?: boolean }>;
}) {
  const o = ownership(owner);
  if (!o.locked) return children;
  return (
    <Tooltip title={o.reason}>
      {/* A disabled button fires no pointer/focus events: the focusable wrapper carries the tooltip. */}
      <Box component="span" tabIndex={0} sx={{ display: "inline-flex" }}>
        {cloneElement(children, { disabled: true })}
      </Box>
    </Tooltip>
  );
}
