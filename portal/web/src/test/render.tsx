// renderWithProviders -- render UI inside the app's providers (Hermes theme + Emotion cache, router at `path`).
//   const { user } = renderWithProviders(<UsersPage />, { path: "/admin/users" });
//   renderWithProviders(<AppRoutes />, { path: "/admin/roles" })   // the whole route table
// `route` mounts `ui` on a route pattern so useParams works ("/admin/users/:email").
import { render, type RenderResult } from "@testing-library/react";
import userEvent, { type UserEvent } from "@testing-library/user-event";
import type { ReactElement, ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router";
import { HxProvider } from "../hermes/HxLayout";

export interface RenderOptions {
  /** Initial location (path + query), default "/". */
  path?: string;
  /** Route pattern to mount `ui` on (for useParams); default: render `ui` directly. */
  route?: string;
}

export function Providers({ children, path = "/" }: { children: ReactNode; path?: string }) {
  return (
    <HxProvider nonceMeta="csp-nonce">
      <MemoryRouter initialEntries={[path]}>{children}</MemoryRouter>
    </HxProvider>
  );
}

export function renderWithProviders(
  ui: ReactElement,
  { path = "/", route }: RenderOptions = {},
): RenderResult & { user: UserEvent } {
  const user = userEvent.setup();
  const tree = route ? (
    <Routes>
      <Route path={route} element={ui} />
    </Routes>
  ) : (
    ui
  );
  return { user, ...render(<Providers path={path}>{tree}</Providers>) };
}
