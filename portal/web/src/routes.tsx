// The admin route table: path under /admin, nav label (= the page's h1) and nav icon. App.tsx and AppShell
// both read it, so a route and its nav entry cannot drift.
import Apps from "@mui/icons-material/AppsOutlined";
import Groups from "@mui/icons-material/GroupsOutlined";
import History from "@mui/icons-material/History";
import Key from "@mui/icons-material/KeyOutlined";
import LinkIcon from "@mui/icons-material/Link";
import People from "@mui/icons-material/PeopleOutlined";
import Badge from "@mui/icons-material/BadgeOutlined";
import Rule from "@mui/icons-material/Rule";
import StarOutline from "@mui/icons-material/StarBorder";
import type { ReactNode } from "react";

export interface AdminRoute {
  /** Path below /admin (also the directory under src/pages/admin/). */
  path: string;
  label: string;
  icon: ReactNode;
}

export const ADMIN_NAV: readonly AdminRoute[] = [
  { path: "users", label: "Users", icon: <People /> },
  { path: "roles", label: "Roles", icon: <Badge /> },
  { path: "groups", label: "Groups", icon: <Groups /> },
  { path: "default-roles", label: "Default roles", icon: <StarOutline /> },
  { path: "grants", label: "Grants", icon: <Key /> },
  { path: "links", label: "Links", icon: <LinkIcon /> },
  { path: "apps", label: "Apps", icon: <Apps /> },
  { path: "check", label: "Check access", icon: <Rule /> },
  { path: "audit", label: "Audit", icon: <History /> },
];
