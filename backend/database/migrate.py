"""Programmatic access to Alembic migrations."""

from pathlib import Path

from alembic import command
from alembic.config import Config

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def build_alembic_config(database_url: str) -> Config:
    """Build an Alembic config that does not depend on the working directory."""
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    # ConfigParser treats "%" specially, so it must be escaped in URLs.
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    return config


def upgrade_to_head(database_url: str) -> None:
    """Apply all pending migrations."""
    command.upgrade(build_alembic_config(database_url), "head")


def downgrade_to_base(database_url: str) -> None:
    """Revert every migration (used by tests and local resets)."""
    command.downgrade(build_alembic_config(database_url), "base")
