"""Create the schema and load the retail dataset.

Usage::

    python -m backend.database.seeding [--reset] [--seed 42] [--database-url URL]
"""

import argparse
from collections.abc import Sequence

from backend.config import get_settings
from backend.database.engine import create_db_engine
from backend.database.migrate import upgrade_to_head
from backend.database.seeding import (
    SeedConfig,
    clear_data,
    generate_dataset,
    is_empty,
    load_dataset,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create the schema and load the retail dataset.")
    parser.add_argument("--database-url", help="Defaults to DATABASE_URL / the .env setting.")
    parser.add_argument("--seed", type=int, default=SeedConfig().seed, help="Random seed.")
    parser.add_argument("--reset", action="store_true", help="Delete existing data first.")
    args = parser.parse_args(argv)

    database_url: str = args.database_url or get_settings().database_url
    upgrade_to_head(database_url)

    engine = create_db_engine(database_url)
    try:
        if args.reset:
            clear_data(engine)
        elif not is_empty(engine):
            print("The database already contains data. Re-run with --reset to replace it.")
            return 1
        counts = load_dataset(engine, generate_dataset(SeedConfig(seed=args.seed)))
    finally:
        engine.dispose()

    print(f"Loaded seed {args.seed} into {database_url}")
    for table, count in counts.items():
        print(f"  {table:<12} {count:>7,}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
