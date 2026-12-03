# backend/database/seeding

Generates and loads the deterministic retail dataset.

| File | Purpose |
|---|---|
| `catalog.py` | Static reference data: regions and cities, product catalog, category characteristics, name pools. |
| `patterns.py` | Every knob that shapes the data, including the planted business patterns. |
| `generator.py` | Builds the dataset in memory from a `SeedConfig`. No database access. |
| `loader.py` | Loads a dataset into a database, checks emptiness, and clears data. |
| `__main__.py` | Command line: `python -m backend.database.seeding [--reset] [--seed N]`. |

The same seed always produces the same rows. See `datasets/PATTERNS.md` for the patterns.
