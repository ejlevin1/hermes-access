import { EmptyState } from "../../../components/PageStates";
import { Page, PageHeader } from "../../../hermes/HxLayout";

// Stub: the page lane replaces the body; keep exactly one h1.
export default function GroupsPage() {
  return (
    <Page>
      <PageHeader title="Groups" />
      <EmptyState title="No groups yet" />
    </Page>
  );
}
