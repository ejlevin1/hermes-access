// LockedNotice -- the "you cannot change this here" note for objects another owner manages (409 `owned`).
import LockOutlined from "@mui/icons-material/LockOutlined";
import { Alert, AlertTitle } from "@mui/material";
import { useId } from "react";
import { ownership } from "./OwnerChip";

export function LockedNotice({ owner, message }: { owner?: string | null; message?: string }) {
  const titleId = useId();
  const o = ownership(owner);
  const text = message ?? `This is ${o.reason ?? "owned by another owner"}; change it there, not here.`;
  return (
    <Alert severity="info" icon={<LockOutlined />} role="note" aria-labelledby={titleId}>
      <AlertTitle id={titleId}>Locked</AlertTitle>
      {text}
    </Alert>
  );
}
