import { EmptyState } from "../../../components/PageStates";
import { Page, PageHeader } from "../../../hermes/HxLayout";

// Stub: the page lane replaces the body; keep exactly one h1.
export default function GrantsPage() {
  return (
    <Page>
      <PageHeader title="Grants" />
      <EmptyState title="No grants yet" />
    </Page>
  );
}
