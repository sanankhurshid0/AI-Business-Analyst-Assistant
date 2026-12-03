"""Small helpers shared by several test modules."""

from pathlib import Path


def sqlite_url(path: Path) -> str:
    """Build a SQLAlchemy URL for a SQLite file (forward slashes work on every OS)."""
    return f"sqlite:///{path.as_posix()}"
