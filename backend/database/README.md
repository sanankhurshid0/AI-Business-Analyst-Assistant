# backend/database

Database plumbing: engines, migrations and seed data.

| Path | Purpose |
|---|---|
| `engine.py` | `create_db_engine` (SQLite gets foreign keys switched on) and `create_session_factory`. |
| `migrate.py` | Run Alembic programmatically, independent of the working directory. |
| `migrations/` | Alembic environment and versioned migrations. |
| `seeding/` | Dataset generator, loader and command line. |

```bash
python -m backend.database.seeding --reset    # migrate and load the dataset
alembic upgrade head                          # migrate only
```

The read-only query executor is added in Phase 8 with the SQL safety pipeline.

**Status:** Implemented in Phase 3.
