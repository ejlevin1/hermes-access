import { EmptyState } from "../../../components/PageStates";
import { Page, PageHeader } from "../../../hermes/HxLayout";

// Stub: the page lane replaces the body; keep exactly one h1.
export default function CheckPage() {
  return (
    <Page>
      <PageHeader title="Check access" />
      <EmptyState title="Nothing checked yet" />
    </Page>
  );
}
