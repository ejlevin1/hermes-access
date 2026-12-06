// The route table: "/" landing, "/admin" -> "/admin/users", one route per ADMIN_NAV entry, anything else ->
// the not-found page. Each page module lives in src/pages/<...>/index.tsx and default-exports the page.
import type { ComponentType } from "react";
import { Navigate, Route, Routes } from "react-router";
import { AppShell } from "./components/AppShell";
import AppsPage from "./pages/admin/apps";
import AuditPage from "./pages/admin/audit";
import CheckPage from "./pages/admin/check";
import DefaultRolesPage from "./pages/admin/default-roles";
import GrantsPage from "./pages/admin/grants";
import GroupsPage from "./pages/admin/groups";
import LinksPage from "./pages/admin/links";
import RolesPage from "./pages/admin/roles";
import UsersPage from "./pages/admin/users";
import LandingPage from "./pages/landing";
import NotFoundPage from "./pages/not-found";
import { ADMIN_NAV } from "./routes";

const ADMIN_PAGES: Record<string, ComponentType> = {
  users: UsersPage,
  roles: RolesPage,
  groups: GroupsPage,
  "default-roles": DefaultRolesPage,
  grants: GrantsPage,
  links: LinksPage,
  apps: AppsPage,
  check: CheckPage,
  audit: AuditPage,
};

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<AppShell variant="landing" />}>
        <Route index element={<LandingPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
      <Route path="admin" element={<AppShell variant="admin" />}>
        <Route index element={<Navigate to="/admin/users" replace />} />
        {ADMIN_NAV.map(({ path }) => {
          const PageComponent = ADMIN_PAGES[path] ?? NotFoundPage;
          return <Route key={path} path={path} element={<PageComponent />} />;
        })}
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
