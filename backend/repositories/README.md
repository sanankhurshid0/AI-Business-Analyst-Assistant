# backend/repositories

Data access. Repositories talk to the database and return typed schemas; they contain no
business rules.

| File | Purpose |
|---|---|
| `schema_repository.py` | Inspects the live database (tables, columns, keys, constraints, indexes) and adds business definitions from the ORM models. |
| `table_repository.py` | Reads the first rows of a table. Table names are resolved against the ORM metadata, never spliced into SQL. |

The conversation state store arrives in Phase 12.

**Status:** Implemented in Phase 4.
