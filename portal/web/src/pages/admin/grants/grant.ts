// Pure helpers of the "New grant" builder: action suggestions, plain-words summary, the GrantPolicyOp.
import type { EntityRefBody, GrantPolicyOp } from "../../../api/generated/access";
import { typeName } from "../../../components/EntityPicker";

export interface GrantDraft {
  effect: "permit" | "forbid";
  principal: EntityRefBody | null;
  action: string;
  resourceType: "Hermes::Profile" | "Hermes::Board";
  /** "" = any resource of the type. */
  resourceId: string;
  /** "" = let the server pick the policy id. */
  policyId: string;
}

/** Every distinct `Hermes::Action::"<id>"` found in the policy texts, sorted. */
export function actionIds(texts: string[]): string[] {
  const found = new Set<string>();
  for (const text of texts) {
    for (const m of text.matchAll(/Hermes::Action::"([^"]+)"/g)) {
      if (m[1]) found.add(m[1]);
    }
  }
  return [...found].sort();
}

/** "Allow role household to chat on any board". */
export function summarize(d: GrantDraft): string {
  if (!d.principal) return "Choose who the grant is for.";
  const action = d.action.trim();
  if (!action) return "Enter an action.";
  const verb = d.effect === "permit" ? "Allow" : "Deny";
  const kind = typeName(d.resourceType).toLowerCase();
  const id = d.resourceId.trim();
  const target = id ? `${kind} ${id}` : `any ${kind}`;
  return `${verb} ${typeName(d.principal.type).toLowerCase()} ${d.principal.id} to ${action} on ${target}`;
}

export function buildGrantOp(d: GrantDraft): GrantPolicyOp | null {
  const action = d.action.trim();
  if (!d.principal || !action) return null;
  const id = d.resourceId.trim();
  const policyId = d.policyId.trim();
  return {
    op: "grant_policy",
    effect: d.effect,
    principal: d.principal,
    action,
    resource_type: d.resourceType,
    resource: id ? { type: d.resourceType, id } : null,
    ...(policyId ? { id: policyId } : {}),
  };
}
