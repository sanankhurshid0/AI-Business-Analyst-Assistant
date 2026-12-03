# backend/services

Application use cases, called by the API layer.

| File | Purpose |
|---|---|
| `schema_service.py` | Serves the schema, one table, table samples and prompt context. Caches the schema; never caches an empty database. Depends on small protocols, so tests use fakes. |
| `schema_context.py` | Renders the schema as compact text for the SQL-generation prompt (used from Phase 7). |

**Status:** Implemented in Phase 4.
