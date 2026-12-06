import { screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { ApiError, ApiErrorKind } from "../api/client";
import { browser } from "../browser";
import { renderWithProviders } from "../test/render";
import { EmptyState, ErrorState, GatewayBanner, Loading } from "./PageStates";

function err(kind: ApiErrorKind, message = "Server said no."): ApiError {
  return { ok: false, kind, status: 400, code: kind, message };
}

describe("Loading", () => {
  it("is a labelled live status", () => {
    renderWithProviders(<Loading label="Loading users" />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading users");
    expect(screen.getByRole("progressbar", { name: "Loading users" })).toBeInTheDocument();
  });
});

describe("EmptyState", () => {
  it("shows its title, text and action", () => {
    renderWithProviders(
      <EmptyState title="No users yet" action={<button type="button">Invite</button>}>
        Invite someone to start.
      </EmptyState>,
    );
    expect(screen.getByRole("heading", { name: "No users yet" })).toBeInTheDocument();
    expect(screen.getByText("Invite someone to start.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Invite" })).toBeInTheDocument();
  });
});

describe("ErrorState", () => {
  it("auth: sign-in expired with a Sign in again button that reloads", async () => {
    const reload = vi.spyOn(browser, "reload").mockImplementation(() => undefined);
    const { user } = renderWithProviders(<ErrorState error={err("auth")} />);
    expect(screen.getByRole("heading", { name: "Your sign-in expired" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Sign in again" }));
    expect(reload).toHaveBeenCalledOnce();
  });

  it("disabled: access disabled", () => {
    renderWithProviders(<ErrorState error={err("disabled")} />);
    expect(screen.getByRole("heading", { name: "Your access is disabled" })).toBeInTheDocument();
  });

  it("admin_required: Admins only with a link home", () => {
    renderWithProviders(<ErrorState error={err("admin_required")} />);
    expect(screen.getByRole("heading", { name: "Admins only" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Go to your apps" })).toHaveAttribute("href", "/");
  });

  it("owned: the locked notice with the server message", () => {
    renderWithProviders(<ErrorState error={err("owned", "owned by app:example-app")} />);
    expect(screen.getByRole("note", { name: "Locked" })).toHaveTextContent("owned by app:example-app");
  });

  it("validation: the issue message", () => {
    renderWithProviders(<ErrorState error={err("validation", "Role household does not exist.")} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Role household does not exist.");
  });

  it("rate_limited: try again in a minute", () => {
    renderWithProviders(<ErrorState error={err("rate_limited")} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Too many requests, try again in a minute");
  });

  it("unavailable: the gateway banner with retry", async () => {
    const onRetry = vi.fn();
    const { user } = renderWithProviders(<ErrorState error={err("unavailable")} onRetry={onRetry} />);
    expect(screen.getByRole("alert")).toHaveTextContent("The access gateway is unreachable");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(onRetry).toHaveBeenCalledOnce();
  });

  it("not_found: not found", () => {
    renderWithProviders(<ErrorState error={err("not_found")} />);
    expect(screen.getByRole("heading", { name: "Not found" })).toBeInTheDocument();
  });

  it.each<ApiErrorKind>(["other", "generation_moved"])(
    "%s: generic error with the message and retry",
    (kind) => {
      renderWithProviders(<ErrorState error={err(kind, "Boom.")} onRetry={() => undefined} />);
      expect(screen.getByRole("alert")).toHaveTextContent("Boom.");
      expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
    },
  );

  it("uses the requested heading level", () => {
    renderWithProviders(<ErrorState error={err("auth")} level={1} />);
    expect(screen.getByRole("heading", { level: 1, name: "Your sign-in expired" })).toBeInTheDocument();
  });
});

describe("GatewayBanner", () => {
  it("is an alert, without retry when no handler", () => {
    renderWithProviders(<GatewayBanner />);
    expect(screen.getByRole("alert")).toHaveTextContent("The access gateway is unreachable");
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });
});
