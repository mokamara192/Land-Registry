# syntax=docker/dockerfile:1.7
# ---------------------------------------------------------------------------
# SL-DLRBVP Web — Next.js
# Build context is the MONOREPO ROOT, because this app consumes workspace
# packages (@sl-dlrbvp/shared-types, @sl-dlrbvp/validation).
# PROTOTYPE image. Development configuration; not hardened for production.
# ---------------------------------------------------------------------------

# Keep in sync with the root package.json "packageManager" field.
ARG PNPM_VERSION=12.10.1

# ---------------------------------------------------------------------------
# pnpm-base — single place where the package manager is installed.
#
# Corepack is deliberately NOT used here. `corepack enable` only installs a
# shim; the real pnpm tarball is fetched lazily during the first `pnpm`
# invocation, and Corepack's download timeout is not configurable. On a slow
# or throttled link that download aborts and takes the whole `pnpm install`
# layer down with it.
#
# Installing pnpm explicitly with npm fixes that at the source:
#   * npm's fetch timeout and retry policy ARE configurable (flags below),
#   * the download becomes its own cacheable layer, so a later failure does
#     not discard it and a retry does not re-download pnpm,
#   * the pnpm version is materialised in the image instead of resolved at
#     run time.
# ---------------------------------------------------------------------------
# Pinned by digest (PR1-M10, reproducible builds). Node 24.22.0. Keep both stages on the
# same digest; update tag and digest together, deliberately.
FROM node:24-slim@sha256:a5f4366e834695d5f363b920c104953a535d3a9864d1bdf74566a0ebe01daee5 AS pnpm-base
ARG PNPM_VERSION
ENV PNPM_HOME=/pnpm
ENV PATH=$PNPM_HOME:$PATH
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm install -g \
        --fetch-timeout=1800000 \
        --fetch-retries=5 \
        --fetch-retry-mintimeout=20000 \
        --fetch-retry-maxtimeout=600000 \
        "pnpm@${PNPM_VERSION}" \
    && pnpm --version

# ---------------------------------------------------------------------------
FROM pnpm-base AS deps
WORKDIR /repo

# Manifests only, so the dependency layer caches independently of source.
COPY package.json pnpm-workspace.yaml pnpm-lock.yaml .npmrc ./
COPY packages/config/package.json ./packages/config/
COPY packages/shared-types/package.json ./packages/shared-types/
COPY packages/validation/package.json ./packages/validation/
COPY apps/web/package.json ./apps/web/

RUN pnpm install --frozen-lockfile --filter @sl-dlrbvp/web...

# ---------------------------------------------------------------------------
FROM pnpm-base AS builder
WORKDIR /repo

COPY --from=deps /repo/node_modules ./node_modules
COPY package.json pnpm-workspace.yaml pnpm-lock.yaml .npmrc ./
COPY packages ./packages
COPY apps/web ./apps/web
RUN pnpm --filter @sl-dlrbvp/web build

# ---------------------------------------------------------------------------
FROM node:24-slim@sha256:a5f4366e834695d5f363b920c104953a535d3a9864d1bdf74566a0ebe01daee5 AS runner
WORKDIR /app
ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1
ENV PORT=3000
ENV HOSTNAME=0.0.0.0

# Next.js standalone output bundles only what the server needs.
COPY --from=builder /repo/apps/web/.next/standalone ./
COPY --from=builder /repo/apps/web/.next/static ./apps/web/.next/static
COPY --from=builder /repo/apps/web/public ./apps/web/public

RUN useradd --create-home --uid 10002 webuser \
    && chown -R webuser:webuser /app
USER webuser

EXPOSE 3000

CMD ["node", "apps/web/server.js"]
