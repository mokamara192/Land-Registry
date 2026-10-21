# Object store configuration (local development)

`s3-config.json` defines the S3 identity the API uses against the local
development object store. See `docs/architecture/adr/ADR-0012-object-storage.md`
for why this is SeaweedFS rather than MinIO.

> **LOCAL DEVELOPMENT PLACEHOLDERS ONLY.**
> The access key and secret in `s3-config.json` are placeholder development
> credentials for a synthetic-data prototype. They reach only a container on
> your own machine. They must never be reused in any deployment that handles
> real data, and no real credential may ever be committed here.

The values must match `S3_ACCESS_KEY` and `S3_SECRET_KEY` in your `.env`. If you
change one, change both, then recreate the container:

```powershell
docker compose --profile core up -d --force-recreate objectstore
```

The file is mounted read-only into the container at
`/etc/seaweedfs/s3-config.json`. It is parsed strictly, so do not add comment
keys or any field the schema does not define.

Buckets are **not** created here. The API provisions them idempotently at
startup (`ObjectStorageService.ensure_buckets`), so the service that owns the
buckets is the service that creates them.
