import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import {
  makeChangesPreviewResponse,
  makeChangesResponse,
  makeLinksResponse,
  makeRolesResponse,
  makeStoredLinkBody,
} from "../../../test/fixtures";
import { mockApi, networkError, reply } from "../../../test/mockApi";
import { renderWithProviders } from "../../../test/render";
import LinksPage from "./index";

const LINKS = "GET /admin/api/links";
const PREVIEW = "POST /admin/api/changes:preview";
const APPLY = "POST /admin/api/changes";

const adminLink = makeStoredLinkBody({
  id: "docs",
  title: "Docs",
  url: "https://example.com/docs",
  description: "Read the docs.",
  owner: "admin",
  position: 2,
  roles: [],
});
const appLink = makeStoredLinkBody({ position: 1 });

function routes(over: Record<string, unknown> = {}) {
  return {
    [LINKS]: makeLinksResponse({ links: [adminLink, appLink] }),
    "GET /admin/api/roles": makeRolesResponse(),
    [PREVIEW]: makeChangesPreviewResponse(),
    [APPLY]: makeChangesResponse(),
    ...over,
  };
}

function show(over: Record<string, unknown> = {}) {
  const api = mockApi(routes(over) as Parameters<typeof mockApi>[0]);
  const view = renderWithProviders(<LinksPage />, { path: "/admin/links" });
  return { api, ...view };
}

describe("Links page states", () => {
  it("shows a loading state first, then one h1", async () => {
    show();
    expect(screen.getByText("Loading")).toBeInTheDocument();
    await screen.findByRole("table");
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
  });

  it("shows an empty state without links", async () => {
    show({ [LINKS]: makeLinksResponse({ links: [] }) });
    expect(await screen.findByText("No links yet")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "New link" })).toBeInTheDocument();
  });

  it("shows the admin-only page on 403 admin_required", async () => {
    show({ [LINKS]: reply(403, { error: { code: "admin_required", message: "no" } }) });
    expect(await screen.findByText("Admins only")).toBeInTheDocument();
  });

  it("shows the gateway banner on a network error", async () => {
    show({ [LINKS]: networkError() });
    expect(await screen.findByText(/gateway/i)).toBeInTheDocument();
  });

  it("shows the too-many-requests notice on 429", async () => {
    show({ [LINKS]: reply(429, { error: { code: "rate_limited", message: "slow" } }) });
    expect(await screen.findByText(/Too many requests/)).toBeInTheDocument();
  });
});

describe("Links table", () => {
  it("lists position, title, url, roles and owner, ordered by position", async () => {
    show();
    const table = await screen.findByRole("table");
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent("Example app");
    expect(rows[0]).toHaveTextContent("household");
    expect(rows[0]).toHaveTextContent("owned by example-app");
    expect(rows[1]).toHaveTextContent("Docs");
    expect(rows[1]).toHaveTextContent("https://example.com/docs");
    expect(rows[1]).toHaveTextContent("Everyone");
  });

  it("stacks on phones: the table opts in and every cell is labelled", async () => {
    show();
    const table = await screen.findByRole("table");
    expect(table).toHaveAttribute("data-hx-stack");
    const cells = within(within(table).getAllByRole("row")[2] as HTMLElement).getAllByRole("cell");
    expect(cells.map((c) => c.getAttribute("data-label"))).toEqual([
      "Position",
      "Title",
      "URL",
      "Roles",
      "Owner",
      "Actions",
    ]);
  });

  it("locks app-owned links", async () => {
    show();
    await screen.findByRole("table");
    expect(screen.getByRole("button", { name: "Edit Example app" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Delete Example app" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Edit Docs" })).toBeEnabled();
  });
});

describe("Links writes go through ChangeFlow", () => {
  it("creates a link with UpsertLinkOp, then reloads", async () => {
    const { api, user } = show();
    await user.click(await screen.findByRole("button", { name: "New link" }));
    await user.type(screen.getByRole("textbox", { name: /^Id/ }), "wiki");
    await user.type(screen.getByRole("textbox", { name: /^Title/ }), "Wiki");
    await user.type(screen.getByRole("textbox", { name: /^URL/ }), "https://example.com/wiki");
    await user.type(screen.getByRole("textbox", { name: /^Description/ }), "Notes");
    await user.type(screen.getByRole("textbox", { name: /^Icon URL/ }), "https://example.com/w.png");
    await user.clear(screen.getByRole("spinbutton", { name: /^Position/ }));
    await user.type(screen.getByRole("spinbutton", { name: /^Position/ }), "5");
    await user.click(screen.getByRole("combobox", { name: "Roles" }));
    await user.click(await screen.findByRole("option", { name: /household/ }));
    await user.click(screen.getByRole("button", { name: "Review link" }));

    await waitFor(() => {
      expect(api.callsTo(PREVIEW)).toHaveLength(1);
    });
    const op = {
      op: "upsert_link",
      link: {
        id: "wiki",
        title: "Wiki",
        url: "https://example.com/wiki",
        description: "Notes",
        icon: "https://example.com/w.png",
        position: 5,
        roles: ["household"],
      },
    };
    expect(api.callsTo(PREVIEW)[0]?.body).toEqual({ ops: [op] });
    await user.type(await screen.findByRole("textbox", { name: /Reason/ }), "Add a wiki");
    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Apply" })).toBeEnabled();
    });
    await user.click(screen.getByRole("button", { name: "Apply" }));
    await waitFor(() => {
      expect(api.callsTo(APPLY)).toHaveLength(1);
    });
    expect(api.callsTo(APPLY)[0]?.body).toMatchObject({
      ops: [op],
      reason: "Add a wiki",
      expected_generation: 7,
    });
    await waitFor(() => {
      expect(api.callsTo(LINKS).length).toBeGreaterThan(1);
    });
  });

  it("edits an admin link: id is fixed, fields are prefilled", async () => {
    const { api, user } = show();
    await user.click(await screen.findByRole("button", { name: "Edit Docs" }));
    expect(screen.getByRole("textbox", { name: /^Id/ })).toBeDisabled();
    expect(screen.getByRole("textbox", { name: /^Id/ })).toHaveValue("docs");
    const title = screen.getByRole("textbox", { name: /^Title/ });
    await user.clear(title);
    await user.type(title, "Manual");
    await user.click(screen.getByRole("button", { name: "Review link" }));
    await waitFor(() => {
      expect(api.callsTo(PREVIEW)).toHaveLength(1);
    });
    expect(api.callsTo(PREVIEW)[0]?.body).toEqual({
      ops: [
        {
          op: "upsert_link",
          link: {
            id: "docs",
            title: "Manual",
            url: "https://example.com/docs",
            description: "Read the docs.",
            icon: null,
            position: 2,
            roles: [],
          },
        },
      ],
    });
  });

  it("rejects non-http(s) addresses without previewing", async () => {
    const { api, user } = show();
    await user.click(await screen.findByRole("button", { name: "New link" }));
    await user.type(screen.getByRole("textbox", { name: /^Id/ }), "bad");
    await user.type(screen.getByRole("textbox", { name: /^Title/ }), "Bad");
    await user.type(screen.getByRole("textbox", { name: /^URL/ }), "javascript:alert(1)");
    await user.click(screen.getByRole("button", { name: "Review link" }));
    expect(await screen.findByText("Enter an http:// or https:// address.")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: /^URL/ })).toBeInvalid();
    expect(api.callsTo(PREVIEW)).toHaveLength(0);
  });

  it("removes an admin link with RemoveLinkOp", async () => {
    const { api, user } = show();
    await user.click(await screen.findByRole("button", { name: "Delete Docs" }));
    await waitFor(() => {
      expect(api.callsTo(PREVIEW)).toHaveLength(1);
    });
    expect(api.callsTo(PREVIEW)[0]?.body).toEqual({ ops: [{ op: "remove_link", id: "docs" }] });
  });

  it("can remove a link from the keyboard", async () => {
    const { api, user } = show();
    const del = await screen.findByRole("button", { name: "Delete Docs" });
    del.focus();
    await user.keyboard("{Enter}");
    await waitFor(() => {
      expect(api.callsTo(PREVIEW)).toHaveLength(1);
    });
  });
});
