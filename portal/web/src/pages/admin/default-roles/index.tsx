import { EmptyState } from "../../../components/PageStates";
import { Page, PageHeader } from "../../../hermes/HxLayout";

// Stub: the page lane replaces the body; keep exactly one h1.
export default function DefaultRolesPage() {
  return (
    <Page>
      <PageHeader title="Default roles" />
      <EmptyState title="No default roles yet" />
    </Page>
  );
}
