import { screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "../test/render";
import { LockedNotice } from "./LockedNotice";
import { LockedAction, OwnerChip, ownership } from "./OwnerChip";

describe("ownership", () => {
  it.each([
    ["admin", false, "admin", null],
    [undefined, false, "admin", null],
    ["app:example-app", true, "example-app", "owned by example-app"],
    ["sync:entra", true, "entra sync", "owned by entra sync"],
  ])("%s -> locked=%s", (owner, locked, name, reason) => {
    expect(ownership(owner)).toEqual({ locked, name, reason });
  });
});

describe("OwnerChip", () => {
  it("shows owned by <app> for app owners", () => {
    renderWithProviders(<OwnerChip owner="app:example-app" />);
    expect(screen.getByText("owned by example-app")).toBeInTheDocument();
  });

  it("shows admin for admin-owned objects", () => {
    renderWithProviders(<OwnerChip owner="admin" />);
    expect(screen.getByText("admin")).toBeInTheDocument();
  });
});

describe("LockedNotice", () => {
  it("names the owner", () => {
    renderWithProviders(<LockedNotice owner="app:example-app" />);
    expect(screen.getByRole("note", { name: "Locked" })).toHaveTextContent("owned by example-app");
  });

  it("prefers the server message", () => {
    renderWithProviders(<LockedNotice message="Role household is owned by app:example-app." />);
    expect(screen.getByRole("note", { name: "Locked" })).toHaveTextContent(
      "Role household is owned by app:example-app.",
    );
  });
});

describe("LockedAction", () => {
  it("disables the action with the owner as tooltip", async () => {
    const onClick = vi.fn();
    const { user } = renderWithProviders(
      <LockedAction owner="app:example-app">
        <button type="button" onClick={onClick}>
          Delete
        </button>
      </LockedAction>,
    );
    const button = screen.getByRole("button", { name: "Delete" });
    expect(button).toBeDisabled();
    await user.hover(button.parentElement ?? button);
    expect(await screen.findByRole("tooltip")).toHaveTextContent("owned by example-app");
    expect(onClick).not.toHaveBeenCalled();
  });

  it("leaves admin-owned actions alone", () => {
    renderWithProviders(
      <LockedAction owner="admin">
        <button type="button">Delete</button>
      </LockedAction>,
    );
    expect(screen.getByRole("button", { name: "Delete" })).toBeEnabled();
  });
});
