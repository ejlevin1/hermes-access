# portal/web

React 19 + Vite + TypeScript (strict) + MUI 9 UI of the hermes-access portal. Served by the BFF in
`portal/backend`; `index.html` keeps the `__CSP_NONCE__` placeholders, which the BFF fills per request.

## Scripts (Node >= 22)

| Script                                        | What it does                                                                                        |
| --------------------------------------------- | --------------------------------------------------------------------------------------------------- |
| `npm run dev`                                 | regenerate wire types, start Vite                                                                   |
| `npm run build`                               | `tsc -b` + `vite build` into `dist/`                                                                |
| `npm run gen:api`                             | generate `src/api/generated/{access,portal}.ts` from the JSON schemas (`-- --check` fails on drift) |
| `npm run typecheck` / `lint` / `format:check` | tsc, ESLint (no warnings), Prettier                                                                 |
| `npm test`                                    | Vitest (jsdom, no network); `npm test -- src/pages/admin/users` for one directory                   |
| `npm run check`                               | all of the above                                                                                    |
| `npm run browser-suite`                       | Playwright (config owned by the e2e lane)                                                           |

Generated files are not committed: every script regenerates them first.

## Layout

- `src/hermes/` - vendored Hermes design system (`HxProvider`, nonce'd Emotion cache). Lint/prettier-ignored; do not edit.
- `src/api/client.ts` - `apiGet<T>` / `apiPost<T>` -> `ApiResult<T>` with an error `kind`; `src/api/hooks.ts` - `useResource<T>(path)`.
- `src/components/` - `AppShell`, `PageStates` (`Loading`, `EmptyState`, `ErrorState`, `GatewayBanner`), `OwnerChip`,
  `LockedNotice`, `EntityPicker`, `ChangeFlow` (every admin write goes through it).
- `src/pages/<area>/index.tsx` - one page per route, default export, exactly one `h1`. Routes: `src/routes.tsx`.
- `src/test/` - import from `src/test` (`index.ts`): `renderWithProviders(ui, {path})`, `mockApi({"GET /path": body})`
  with `reply(status, body)` / `networkError()`, and `make<Model>()` fixtures for every generated model.

## Rules

No hex colours, px radii, px control heights or `size=` outside `src/hermes/` (ESLint enforces it). Wire types only from
`src/api/generated`. Only the shell lane changes `package.json`, the lockfile and tool configs.
