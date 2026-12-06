// LiveRegion -- a screen-reader-only polite live region for results ("Preview ready", "Applied", counts).
import { Box } from "@mui/material";
import type { ReactNode } from "react";

const SR_ONLY = {
  position: "absolute",
  width: "1px",
  // eslint-disable-next-line no-restricted-syntax -- the screen-reader-only box, not a control height
  height: "1px",
  margin: "-1px",
  padding: 0,
  overflow: "hidden",
  clipPath: "inset(50%)",
  whiteSpace: "nowrap",
  border: 0,
} as const;

export function LiveRegion({ children, testId }: { children: ReactNode; testId?: string }) {
  return (
    <Box aria-live="polite" aria-atomic="true" data-testid={testId} sx={SR_ONLY}>
      {children}
    </Box>
  );
}
