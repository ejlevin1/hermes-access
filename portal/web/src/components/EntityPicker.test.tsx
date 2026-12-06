import { screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import type { EntityRefBody } from "../api/generated/access";
import { makeGroupBody, makeRoleBody, makeUserBody } from "../test/fixtures";
import { renderWithProviders } from "../test/render";
import {
  EntityPicker,
  entityLabel,
  groupOption,
  roleOption,
  userOption,
  type EntityOption,
} from "./EntityPicker";

const OPTIONS: EntityOption[] = [
  userOption(makeUserBody()),
  userOption(makeUserBody({ email: "bob@example.com", name: "Bob Example" })),
  roleOption(makeRoleBody()),
  groupOption(makeGroupBody()),
];

function Harness({ onChange }: { onChange: (v: EntityRefBody | null) => void }) {
  const [value, setValue] = useState<EntityRefBody | null>(null);
  return (
    <EntityPicker
      label="Member"
      options={OPTIONS}
      value={value}
      onChange={(v) => {
        setValue(v);
        onChange(v);
      }}
    />
  );
}

describe("option builders", () => {
  it("build refs and labels", () => {
    expect(userOption(makeUserBody())).toMatchObject({
      ref: { type: "Hermes::User", id: "alice@example.com" },
      label: "Alice Example",
      secondary: "alice@example.com",
    });
    expect(roleOption(makeRoleBody()).ref).toEqual({ type: "Hermes::Role", id: "household" });
    expect(groupOption(makeGroupBody()).label).toBe("Household");
    expect(entityLabel({ type: "Hermes::Profile", id: "assistant" })).toBe("Profile assistant");
  });
});

describe("EntityPicker", () => {
  it("filters by typing and picks with the keyboard", async () => {
    const onChange = vi.fn();
    const { user } = renderWithProviders(<Harness onChange={onChange} />);
    const input = screen.getByRole("combobox", { name: "Member" });
    await user.click(input);
    await user.keyboard("bob");
    const options = screen.getAllByRole("option");
    expect(options).toHaveLength(1);
    expect(options[0]).toHaveTextContent("Bob Example");
    await user.keyboard("{ArrowDown}{Enter}");
    expect(onChange).toHaveBeenLastCalledWith({ type: "Hermes::User", id: "bob@example.com" });
    expect(input).toHaveValue("Bob Example");
  });

  it("shows each option's type", async () => {
    const { user } = renderWithProviders(<Harness onChange={() => undefined} />);
    await user.click(screen.getByRole("combobox", { name: "Member" }));
    expect(screen.getByRole("option", { name: /household.*Role/ })).toBeInTheDocument();
  });

  it("shows a selected value that is missing from the options", () => {
    renderWithProviders(
      <EntityPicker
        label="Role"
        options={[]}
        value={{ type: "Hermes::Role", id: "admin" }}
        onChange={() => undefined}
      />,
    );
    expect(screen.getByRole("combobox", { name: "Role" })).toHaveValue("Role admin");
  });
});
