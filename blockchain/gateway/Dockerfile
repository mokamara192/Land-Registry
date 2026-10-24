# ---------------------------------------------------------------------------
# SL-DLRBVP internal Fabric Gateway adapter (ADR-0015). PROTOTYPE.
# Unit tests run during the build.
# ---------------------------------------------------------------------------
FROM node:22.23.4-bookworm-slim@sha256:de170b39439eb0e5a3444ad7d60b015614a381e10fecae2e30ec9e735122f38d AS build
# pipefail: a failing test run must fail the build even though it is piped to tee.
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
WORKDIR /adapter
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY tsconfig.json ./
COPY src ./src
COPY test ./test
RUN npm run build && npm test 2>&1 | tee /adapter/adapter-test.log

FROM node:22.23.4-bookworm-slim@sha256:de170b39439eb0e5a3444ad7d60b015614a381e10fecae2e30ec9e735122f38d
ENV NODE_ENV=production PORT=8080
WORKDIR /adapter
COPY package.json package-lock.json ./
RUN npm ci --omit=dev --no-audit --no-fund
COPY --from=build /adapter/dist ./dist
COPY --from=build /adapter/adapter-test.log ./adapter-test.log
USER node
EXPOSE 8080
HEALTHCHECK --interval=20s --timeout=5s --start-period=15s --retries=5 \
  CMD node -e "require('http').get('http://127.0.0.1:8080/v1/health',{headers:{authorization:'Bearer '+process.env.FABRIC_ADAPTER_TOKEN}},r=>process.exit(r.statusCode===200?0:1)).on('error',()=>process.exit(1))"
CMD ["node", "dist/src/server.js"]
