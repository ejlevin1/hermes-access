import { EmptyState } from "../../../components/PageStates";
import { Page, PageHeader } from "../../../hermes/HxLayout";

// Stub: the page lane replaces the body; keep exactly one h1.
export default function AppsPage() {
  return (
    <Page>
      <PageHeader title="Apps" />
      <EmptyState title="No apps registered yet" />
    </Page>
  );
}
