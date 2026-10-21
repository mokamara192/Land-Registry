# ADR-0008 — Monorepo layout and tooling

**Status:** Accepted · **Date:** 2026-10-08 · **Milestone:** PR1-M0

## Context

Three applications (API, web, mobile), chaincode, shared TypeScript packages,
infrastructure configuration and documentation must live together so that types,
validation rules and conventions stay consistent. A monorepo is mandated, with a
recommended structure that may be refined.

## Decision

Single Git repository rooted at the workspace root, following the recommended structure
with two minor refinements:

```
apps/{api,web,mobile}
blockchain/{network,chaincode,scripts}
packages/{shared-types,validation,config}
infrastructure/{docker,scripts}
docs/{architecture,database,api,blockchain,security,prototype}
.env.example · .gitignore · docker-compose.yml · AGENTS.md · README.md
```

Refinements versus the recommendation:
1. Directory order is alphabetical (`api`, `web`, `mobile`) — cosmetic only; the same
   three applications exist.
2. Application Dockerfiles live beside their application for build-context simplicity;
   `infrastructure/docker/` holds only infrastructure-container concerns (PostGIS init,
   Keycloak realm import, MinIO bucket init).

**Tooling:** pnpm workspaces for TypeScript packages; a Python virtual environment with
`pyproject.toml` for the API. Shared presets (`tsconfig`, ESLint, Prettier) live in
`packages/config`. `packages/validation` holds Zod schemas consumed by web and mobile and
kept deliberately aligned with the Pydantic models that remain authoritative.

**Naming conventions (locked):** `snake_case` for Python, database tables and columns;
`camelCase` for TypeScript values; `PascalCase` for TypeScript types and React
components; plural `snake_case` table names; kebab-case for directories and route
segments.

## Consequences

- One checkout, one branch, atomic cross-cutting changes.
- Shared types reduce client/server drift, but `packages/validation` and the Pydantic
  schemas are two expressions of the same rules and can diverge; contract tests in M10
  check the critical ones.
- Mobile native folders (`android/`, `ios/`) are committed, which makes the repository
  larger but keeps native configuration reviewable.
- A monorepo makes it easy to create accidental cross-app imports; only
  `packages/*` may be imported by more than one app.

## Alternatives considered

- **Separate repositories per app:** rejected; mandated against, and it would fragment
  shared types and documentation.
- **Nx or Turborepo:** deferred; pnpm workspaces are sufficient at this size, and adding
  a build orchestrator is a decision for when build times justify it.
- **Nesting everything under an extra `sl-dlrbvp/` folder:** rejected; the repository
  itself is `sl-dlrbvp`, so the extra level adds nothing.
