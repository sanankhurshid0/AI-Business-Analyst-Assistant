# datasets

Documentation for the retail sales dataset, and the place where the generated
SQLite database is stored.

| File | Purpose |
|---|---|
| `DATA_DICTIONARY.md` | Every table and column, plus the business definitions (revenue, profit, region of an order and so on). |
| `PATTERNS.md` | The business patterns planted in the data. Ground truth for tests and evaluation; never shown to users or the LLM. |
| `retail.db` | The generated SQLite database. Created by the command below and ignored by Git. |

## Generate the database

```bash
python -m backend.database.seeding --reset
```

This applies the migrations and loads the data. The same seed always produces the
same data, so results are reproducible. The generator code lives in
`backend/database/seeding/` (kept inside the `backend` package so it can never be
confused with the unrelated `datasets` library on PyPI).

**Status:** Implemented in Phase 3.
