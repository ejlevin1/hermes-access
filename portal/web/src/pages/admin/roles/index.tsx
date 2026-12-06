import { EmptyState } from "../../../components/PageStates";
import { Page, PageHeader } from "../../../hermes/HxLayout";

// Stub: the page lane replaces the body; keep exactly one h1.
export default function RolesPage() {
  return (
    <Page>
      <PageHeader title="Roles" />
      <EmptyState title="No roles yet" />
    </Page>
  );
}
