import { Alert, AlertTitle, Autocomplete, Box, Button, Link, TextField, Typography } from "@mui/material";
import { useState, type FormEvent } from "react";
import { Link as RouterLink } from "react-router";
import { apiPost, type ApiError } from "../../../api/client";
import type { CheckRequestBody, CheckResponse, UsersResponse } from "../../../api/generated/access";
import { useResource } from "../../../api/hooks";
import { ErrorState } from "../../../components/PageStates";
import { Page, PageHeader, Surface } from "../../../hermes/HxLayout";

type ResourceType = "Hermes::Profile" | "Hermes::Board";

function parseGroups(text: string): string[] | null {
  const groups = text
    .split(",")
    .map((g) => g.trim())
    .filter((g) => g !== "");
  return groups.length > 0 ? groups : null;
}

function ResultCard({ result, email }: { result: CheckResponse; email: string }) {
  const policyIds = result.policy_ids ?? [];
  const errors = result.errors ?? [];
  return (
    <Surface pad>
      <Typography component="h2" variant="h3">
        {result.allow ? "Allowed" : "Denied"}
      </Typography>
      <Typography>
        {email} is {result.allow ? "allowed" : "denied"} at generation {result.generation}.
      </Typography>
      <Typography component="h3" variant="h4">
        Deciding policies
      </Typography>
      {policyIds.length === 0 ? (
        <Typography>No policy decided this check.</Typography>
      ) : (
        <ul aria-label="Deciding policies">
          {policyIds.map((id) => (
            <li key={id}>
              <Link component={RouterLink} to="/admin/grants">
                {id}
              </Link>
            </li>
          ))}
        </ul>
      )}
      {errors.length > 0 && (
        <Alert severity="error">
          <AlertTitle>Evaluation errors</AlertTitle>
          <ul aria-label="Errors">
            {errors.map((e) => (
              <li key={e}>{e}</li>
            ))}
          </ul>
        </Alert>
      )}
    </Surface>
  );
}

export default function CheckPage() {
  const users = useResource<UsersResponse>("/admin/api/users");
  const suggestions = (users.data?.users ?? []).map((u) => u.email);
  const [email, setEmail] = useState("");
  const [action, setAction] = useState("");
  const [type, setType] = useState<ResourceType>("Hermes::Profile");
  const [resourceId, setResourceId] = useState("");
  const [groups, setGroups] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ data: CheckResponse; email: string } | null>(null);
  const [error, setError] = useState<ApiError | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const body: CheckRequestBody = {
      email: email.trim(),
      action: action.trim(),
      resource: { type, id: resourceId.trim() },
      context: {},
      groups: parseGroups(groups),
    };
    setBusy(true);
    const res = await apiPost<CheckResponse>("/admin/api/check", body);
    setBusy(false);
    if (res.ok) {
      setResult({ data: res.data, email: body.email });
      setError(null);
    } else {
      setResult(null);
      setError(res);
    }
  }

  const ready = email.trim() !== "" && action.trim() !== "" && resourceId.trim() !== "";
  return (
    <Page>
      <PageHeader title="Check access" />
      <Surface pad>
        <Box
          component="form"
          onSubmit={(e: FormEvent) => void submit(e)}
          sx={(t) => ({ display: "grid", gap: `${String(t.hx.d.space.s)}px` })}
        >
          <Autocomplete
            freeSolo
            options={suggestions}
            inputValue={email}
            onInputChange={(_, value) => {
              setEmail(value);
            }}
            renderInput={(params) => <TextField {...params} label="Email" required />}
          />
          <TextField
            label="Action"
            required
            value={action}
            onChange={(e) => {
              setAction(e.target.value);
            }}
            helperText="A Hermes action, for example profile.view"
          />
          <TextField
            label="Resource type"
            select
            required
            value={type}
            onChange={(e) => {
              setType(e.target.value as ResourceType);
            }}
            slotProps={{ select: { native: true } }}
          >
            <option value="Hermes::Profile">Profile</option>
            <option value="Hermes::Board">Board</option>
          </TextField>
          <TextField
            label="Resource id"
            required
            value={resourceId}
            onChange={(e) => {
              setResourceId(e.target.value);
            }}
          />
          <TextField
            label="Groups (optional)"
            value={groups}
            onChange={(e) => {
              setGroups(e.target.value);
            }}
            helperText="Comma-separated group ids; leave empty when unknown"
          />
          <Box>
            <Button type="submit" variant="contained" disabled={!ready || busy}>
              Check access
            </Button>
          </Box>
        </Box>
      </Surface>
      <div aria-live="polite" role="region" aria-label="Check result">
        {result && <ResultCard result={result.data} email={result.email} />}
        {error && <ErrorState error={error} />}
      </div>
    </Page>
  );
}
