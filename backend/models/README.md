# backend/models

SQLAlchemy ORM models.

- `base.py`: the declarative base and the constraint naming convention.
- `retail.py`: the nine retail tables (`regions`, `categories`, `employees`, `customers`, `products`, `orders`, `sales`, `returns`, `inventory`).
- `dashboard.py`: `Dashboard` / `DashboardWidget` (Phase 11) — this application's own saved-dashboard records, not retail data. Excluded from schema discovery (`backend/repositories/schema_repository.py`), so never visible to the LLM.

See `docs/database-design.md` and `datasets/DATA_DICTIONARY.md` for the retail schema,
and `docs/dashboards.md` for the dashboard tables.

**Status:** Retail tables implemented in Phase 3; dashboard tables implemented in Phase 11.
