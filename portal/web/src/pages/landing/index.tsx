import { EmptyState } from "../../components/PageStates";
import { Page, PageHeader } from "../../hermes/HxLayout";

// Stub: the page lane replaces the body; keep exactly one h1.
export default function LandingPage() {
  return (
    <Page>
      <PageHeader title="Your apps" />
      <EmptyState title="No apps yet" />
    </Page>
  );
}
