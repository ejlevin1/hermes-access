import { Link } from "@mui/material";
import { Link as RouterLink } from "react-router";
import { EmptyState } from "../../components/PageStates";
import { Page, PageHeader } from "../../hermes/HxLayout";

export default function NotFoundPage() {
  return (
    <Page narrow>
      <PageHeader title="Page not found" />
      <EmptyState
        title="There is nothing at this address"
        action={
          <Link component={RouterLink} to="/">
            Go to your apps
          </Link>
        }
      />
    </Page>
  );
}
