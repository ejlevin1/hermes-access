// Pure helpers of the link form: http(s) validation and the UpsertLinkOp.
import type { StoredLinkBody, UpsertLinkOp } from "../../../api/generated/access";

export interface LinkDraft {
  id: string;
  title: string;
  url: string;
  description: string;
  /** "" = no icon. */
  icon: string;
  /** Text of the number field. */
  position: string;
  roles: string[];
}

export type LinkErrors = Partial<Record<"id" | "title" | "url" | "icon" | "position", string>>;

export function isHttpUrl(value: string): boolean {
  try {
    const u = new URL(value.trim());
    return u.protocol === "http:" || u.protocol === "https:";
  } catch {
    return false;
  }
}

export function draftFromLink(link: StoredLinkBody): LinkDraft {
  return {
    id: link.id,
    title: link.title,
    url: link.url,
    description: link.description ?? "",
    icon: link.icon ?? "",
    position: String(link.position ?? 0),
    roles: link.roles ?? [],
  };
}

export function buildLinkOp(d: LinkDraft): { op: UpsertLinkOp | null; errors: LinkErrors } {
  const errors: LinkErrors = {};
  const id = d.id.trim();
  const title = d.title.trim();
  const url = d.url.trim();
  const icon = d.icon.trim();
  const position = Number(d.position.trim() === "" ? "0" : d.position);
  if (!id) errors.id = "Enter an id.";
  if (!title) errors.title = "Enter a title.";
  if (!isHttpUrl(url)) errors.url = "Enter an http:// or https:// address.";
  if (icon && !isHttpUrl(icon)) errors.icon = "Enter an http:// or https:// address, or leave empty.";
  if (!Number.isInteger(position)) errors.position = "Enter a whole number.";
  if (Object.keys(errors).length > 0) return { op: null, errors };
  return {
    op: {
      op: "upsert_link",
      link: {
        id,
        title,
        url,
        description: d.description.trim(),
        icon: icon || null,
        position,
        roles: d.roles,
      },
    },
    errors,
  };
}
