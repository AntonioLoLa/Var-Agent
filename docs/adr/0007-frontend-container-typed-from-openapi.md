# 0007. A separate frontend container, typed from the OpenAPI spec

**Status:** accepted

## Context

The first UI was a static page served by the API. Showing evaluation charts, history and a
full decision report outgrew hand-written JS, and an untyped client silently breaks when the
API changes.

## Decision

- Vue 3 + TypeScript + Vite, built in a Node stage and served by unprivileged nginx in its
  own container. nginx proxies `/api` to the api service, so there is one origin and no CORS.
- `make openapi` exports `docs/openapi.json` and generates `src/api/schema.d.ts` from it
  with `openapi-typescript`. A backend test fails when the spec drifts from the code; CI
  fails when the generated types drift from the spec; `vue-tsc` fails when the UI no longer
  matches the types.
- Response fields with a default are marked required in the schema (`ApiModel`), so the
  types match what the API actually returns.

## Consequences

- A breaking API change shows up as a compile error, not a blank panel.
- A Node toolchain joins the project, but only for development and the image build.
