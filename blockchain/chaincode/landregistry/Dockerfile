# ---------------------------------------------------------------------------
# SL-DLRBVP landregistry chaincode, run as a service (ADR-0015).
# PROTOTYPE. Unit tests run during the build, so an image only exists if the
# contract's tests pass.
# ---------------------------------------------------------------------------
FROM node:22.23.4-bookworm-slim@sha256:de170b39439eb0e5a3444ad7d60b015614a381e10fecae2e30ec9e735122f38d AS build
# pipefail: a failing test run must fail the build even though it is piped to tee.
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
WORKDIR /cc
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY tsconfig.json ./
COPY src ./src
COPY test ./test
RUN npm run build && npm test 2>&1 | tee /cc/chaincode-test.log

FROM node:22.23.4-bookworm-slim@sha256:de170b39439eb0e5a3444ad7d60b015614a381e10fecae2e30ec9e735122f38d
ENV NODE_ENV=production \
    CHAINCODE_SERVER_ADDRESS=0.0.0.0:9999
WORKDIR /cc
COPY package.json package-lock.json ./
RUN npm ci --omit=dev --no-audit --no-fund
COPY --from=build /cc/dist ./dist
COPY --from=build /cc/chaincode-test.log ./chaincode-test.log
COPY docker-entrypoint.sh ./docker-entrypoint.sh
RUN chmod 0755 ./docker-entrypoint.sh
USER node
EXPOSE 9999
ENTRYPOINT ["./docker-entrypoint.sh"]
