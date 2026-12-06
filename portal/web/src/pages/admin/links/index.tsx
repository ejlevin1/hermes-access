import { EmptyState } from "../../../components/PageStates";
import { Page, PageHeader } from "../../../hermes/HxLayout";

// Stub: the page lane replaces the body; keep exactly one h1.
export default function LinksPage() {
  return (
    <Page>
      <PageHeader title="Links" />
      <EmptyState title="No links yet" />
    </Page>
  );
}
