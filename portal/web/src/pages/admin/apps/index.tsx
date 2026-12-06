import { Table, TableBody, TableCell, TableHead, TableRow } from "@mui/material";
import type { AppsResponse } from "../../../api/generated/access";
import { useResource } from "../../../api/hooks";
import { EmptyState, ErrorState, Loading } from "../../../components/PageStates";
import { Page, PageHeader, Surface } from "../../../hermes/HxLayout";

export default function AppsPage() {
  const res = useResource<AppsResponse>("/admin/api/apps");
  const apps = res.data?.apps ?? [];
  return (
    <Page>
      <PageHeader title="Apps" />
      {res.state === "loading" && <Loading label="Loading apps" />}
      {res.state === "error" && res.error && <ErrorState error={res.error} onRetry={res.reload} />}
      {res.state === "ready" && apps.length === 0 && (
        <EmptyState title="No apps registered yet">
          Apps register themselves with the access gateway; they appear here once they do.
        </EmptyState>
      )}
      {res.state === "ready" && apps.length > 0 && (
        <Surface>
          <Table data-hx-stack aria-label="Registered apps">
            <TableHead>
              <TableRow>
                <TableCell>Name</TableCell>
                <TableCell>Namespace</TableCell>
                <TableCell>Manifest version</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {apps.map((a) => (
                <TableRow key={a.name}>
                  <TableCell data-label="Name">{a.name}</TableCell>
                  <TableCell data-label="Namespace">{a.namespace}</TableCell>
                  <TableCell data-label="Manifest">{a.manifest_v}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Surface>
      )}
    </Page>
  );
}
