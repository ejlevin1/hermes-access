// One preview -> reason -> apply flow per write family, the ownership lock, generation_moved, the keyboard.
import { ALICE, BOB, applyChange, changeDialog, expect, pick, test } from "./fixtures";

test("role membership: preview shows who loses access, apply writes it with the reason", async ({
  page,
  signIn,
  shot,
}) => {
  await signIn({ email: ALICE });
  await page.goto("/admin/users");
  await page.getByRole("button", { name: "Open bob@example.com" }).click();
  await page.getByRole("button", { name: "Remove role household" }).click();
  const dialog = changeDialog(page);
  await expect(dialog.getByRole("heading", { name: "Loses access (1)" })).toBeVisible();
  await expect(dialog.getByRole("list", { name: "Loses access" })).toContainText("bob@example.com");
  await expect(dialog.getByRole("button", { name: "Apply" })).toBeEnabled();
  await dialog.getByRole("button", { name: "Apply" }).click();
  await expect(dialog.getByText("A reason is required; it goes into the audit log.")).toBeVisible();
  await shot("change-preview");
  await applyChange(page, "Bob left the household");
  await page.goto("/admin/users");
  await expect(page.getByRole("row", { name: /bob@example.com/ })).not.toContainText("household");
  await page.goto("/admin/audit");
  await expect(page.getByRole("cell", { name: "Bob left the household" })).toBeVisible();
});

test("role membership: adding a role shows the gain", async ({ page, signIn }) => {
  await signIn({ email: ALICE });
  await page.goto("/admin/users");
  await page.getByRole("button", { name: "Open bob@example.com" }).click();
  const drawer = page.getByRole("dialog", { name: "Bob Example" });
  await pick(page, drawer, "Add role", "admin");
  await drawer.getByRole("button", { name: "Add role" }).click();
  const dialog = changeDialog(page);
  await expect(dialog.getByRole("list", { name: "Gains access" })).toContainText("bob@example.com");
  await applyChange(page, "Bob helps administer");
  await expect(drawer.getByRole("list", { name: "Roles" })).toContainText("admin");
});

test("default roles: save the list, then apply it to everyone", async ({ page, signIn }) => {
  await signIn({ email: ALICE });
  await page.goto("/admin/default-roles");
  await pick(page, page, "Add a role", "admin");
  await page.getByRole("button", { name: "Save" }).click();
  await applyChange(page, "New people also get admin");
  await expect(page.getByRole("list", { name: "Default roles" })).toContainText("admin");
  await page.getByRole("button", { name: "Apply to all users" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Continue" }).click();
  const dialog = changeDialog(page);
  await expect(dialog.getByRole("list", { name: "Gains access" })).toContainText("bob@example.com");
  await applyChange(page, "Everyone gets the defaults");
  await page.goto("/admin/users");
  await expect(page.getByRole("row", { name: /bob@example.com/ })).toContainText("admin");
  await expect(page.getByRole("row", { name: /carol@example.com/ })).not.toContainText("admin");
});

test("grant builder: permit a role on a profile", async ({ page, signIn, shot }) => {
  await signIn({ email: ALICE });
  await page.goto("/admin/grants");
  await page.getByRole("button", { name: "New grant" }).click();
  const form = page.getByRole("form", { name: "New grant" });
  await pick(page, form, "Principal", "household");
  await form.getByRole("combobox", { name: "Action" }).fill("chat");
  await form.getByRole("textbox", { name: "Resource id" }).fill("assistant");
  await expect(form.getByText(/household/).last()).toBeVisible();
  await shot("grant-builder");
  await form.getByRole("button", { name: "Review grant" }).click();
  const dialog = changeDialog(page);
  await expect(dialog.getByRole("list", { name: "Gains access" })).toContainText("bob@example.com");
  await applyChange(page, "Household may chat with the assistant");
  await expect(
    page.getByRole("cell", { name: /grant-permit-household-chat-assistant/ }).first(),
  ).toBeVisible();
});

test("links: create a link and show it on the landing page", async ({ page, signIn }) => {
  await signIn({ email: ALICE });
  await page.goto("/admin/links");
  await page.getByRole("button", { name: "New link" }).click();
  const form = page.getByRole("form", { name: "New link" });
  await form.getByRole("textbox", { name: "Id" }).fill("docs");
  await form.getByRole("textbox", { name: "Title" }).fill("Household docs");
  await form.getByRole("textbox", { name: "URL", exact: true }).fill("https://docs.example.com/");
  await pick(page, form, "Roles", "household");
  await form.getByRole("button", { name: "Review link" }).click();
  await applyChange(page, "Share the docs");
  await expect(page.getByRole("cell", { name: "https://docs.example.com/" })).toBeVisible();
  await signIn({ email: BOB });
  await page.goto("/");
  await expect(page.getByRole("link", { name: /Household docs/ })).toHaveAttribute(
    "href",
    "https://docs.example.com/",
  );
});

test("user disable: the user then sees the disabled page", async ({ page, signIn }) => {
  await signIn({ email: ALICE });
  await page.goto("/admin/users");
  await page.getByRole("button", { name: "Open bob@example.com" }).click();
  await page.getByRole("button", { name: "Disable" }).click();
  await page.getByRole("dialog").last().getByRole("button", { name: "Disable" }).click();
  await applyChange(page, "Bob moved away");
  await page.goto("/admin/users");
  await expect(page.getByRole("row", { name: /bob@example.com/ })).toContainText("disabled");
});

test("ownership lock: an app-owned role cannot be removed or deleted", async ({ page, signIn, shot }) => {
  await signIn({ email: ALICE });
  await page.goto("/admin/roles");
  await expect(page.getByRole("button", { name: "Delete example-app:operator" })).toBeDisabled();
  await page.goto("/admin/users");
  await page.getByRole("button", { name: "Open alice@example.com" }).click();
  await page.getByRole("button", { name: "Remove role example-app:operator" }).click();
  const dialog = changeDialog(page);
  await expect(dialog.getByText(/owned by example-app/).first()).toBeVisible();
  await expect(dialog.getByRole("button", { name: "Apply" })).toBeDisabled();
  await shot("change-locked");
  await dialog.getByRole("button", { name: "Cancel" }).click();
  await expect(dialog).toBeHidden();
});

test("generation_moved: apply re-previews on its own and keeps the reason", async ({
  page,
  signIn,
  control,
}) => {
  await signIn({ email: ALICE });
  await page.goto("/admin/users");
  await page.getByRole("button", { name: "Open bob@example.com" }).click();
  await page.getByRole("button", { name: "Remove role household" }).click();
  const dialog = changeDialog(page);
  await expect(dialog.getByText("access decisions checked.")).toBeVisible();
  await dialog.getByRole("textbox", { name: "Reason" }).fill("Bob left the household");
  await control.move();
  await dialog.getByRole("button", { name: "Apply" }).click();
  await expect(dialog.getByText("The data changed since the preview")).toBeVisible();
  await expect(dialog.getByRole("textbox", { name: "Reason" })).toHaveValue("Bob left the household");
  await expect(dialog.getByText("access decisions checked.")).toBeVisible();
  await dialog.getByRole("button", { name: "Apply" }).click();
  await expect(dialog).toBeHidden();
  await page.goto("/admin/audit");
  await expect(page.getByRole("cell", { name: "Bob left the household" })).toBeVisible();
});

test("keyboard only: change the default roles and land back on the page", async ({ page, signIn }) => {
  await signIn({ email: ALICE });
  await page.goto("/admin/default-roles");
  const add = page.getByRole("combobox", { name: "Add a role" });
  await add.focus();
  await page.keyboard.type("admin");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  await expect(add).toHaveValue("admin");
  const save = page.getByRole("button", { name: "Save" });
  await expect(save).toBeEnabled();
  await save.focus();
  await page.keyboard.press("Enter");
  const dialog = changeDialog(page);
  await expect(dialog.getByText("access decisions checked.")).toBeVisible();
  await expect(dialog.getByRole("textbox", { name: "Reason" })).toBeFocused();
  await page.keyboard.type("Keyboard only");
  await page.keyboard.press("Enter");
  await expect(dialog).toBeHidden();
  await expect(page.getByRole("list", { name: "Default roles" })).toContainText("admin");
  // Escape closes a dialog with the keyboard and focus goes back to the button that opened it.
  await page.getByRole("button", { name: "Apply to all users" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog").getByRole("button", { name: "Continue" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Apply to all users" })).toBeFocused();
});

test("focus is not lost to the page body after a change is applied", async ({ page, signIn }) => {
  test.fail(
    true,
    "OPEN-FOCUS-1: after Apply on Default roles the opener (Save) becomes disabled, so focus falls to <body>",
  );
  await signIn({ email: ALICE });
  await page.goto("/admin/default-roles");
  await pick(page, page, "Add a role", "admin");
  await page.getByRole("button", { name: "Save" }).press("Enter");
  await applyChange(page, "Focus check");
  await expect(page.locator("body")).not.toBeFocused();
});
