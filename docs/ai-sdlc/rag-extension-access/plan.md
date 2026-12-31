# Plan: the RAG extension deploys, and only for callers with a token

Finding 10 of the 2026-12-30 code audit.

- Point the Argo CD Application at `extensions/ai/rag-service`, which exists.
- `/api/v1/query` and `/api/v1/stats` need a bearer token and fail closed. The token
  comes from OpenBao through an ExternalSecret.
- The Weaviate client is synchronous, so its routes are plain functions that run in the
  thread pool.
- Health output no longer names the Weaviate server.

Not in scope: publishing the `rag-service` image. Without one the pods cannot start.

## Verification Strategy

Tests that fail on `main` first: each data route without, with a wrong and with no
configured token; health output; Weaviate calls off the event loop; every extension
Application's source path exists. No cluster check is claimed.
