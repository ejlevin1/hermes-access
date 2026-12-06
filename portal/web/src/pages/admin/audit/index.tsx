import { EmptyState } from "../../../components/PageStates";
import { Page, PageHeader } from "../../../hermes/HxLayout";

// Stub: the page lane replaces the body; keep exactly one h1.
export default function AuditPage() {
  return (
    <Page>
      <PageHeader title="Audit" />
      <EmptyState title="No audit entries yet" />
    </Page>
  );
}
