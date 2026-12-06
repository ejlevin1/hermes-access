import { EmptyState } from "../../../components/PageStates";
import { Page, PageHeader } from "../../../hermes/HxLayout";

// Stub: the page lane replaces the body; keep exactly one h1.
export default function UsersPage() {
  return (
    <Page>
      <PageHeader title="Users" />
      <EmptyState title="No users yet" />
    </Page>
  );
}
