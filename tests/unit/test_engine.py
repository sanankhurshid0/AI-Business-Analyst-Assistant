"""Unit tests for engine and session factories."""

from pathlib import Path

from sqlalchemy import text

from backend.database.engine import (
    create_db_engine,
    create_session_factory,
    is_database_reachable,
    is_sqlite,
)


def test_is_sqlite_detects_backend() -> None:
    assert is_sqlite("sqlite:///./retail.db")
    assert not is_sqlite("postgresql+psycopg://user:pass@localhost/retail")


def test_sqlite_connections_enforce_foreign_keys(tmp_path: Path) -> None:
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'fk.db').as_posix()}")

    with engine.connect() as connection:
        assert connection.execute(text("PRAGMA foreign_keys")).scalar_one() == 1
    engine.dispose()


def test_session_factory_sessions_are_bound_to_the_engine(tmp_path: Path) -> None:
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'session.db').as_posix()}")

    with create_session_factory(engine)() as session:
        assert session.get_bind() is engine
    engine.dispose()


def test_reachable_database_is_detected(tmp_path: Path) -> None:
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'ok.db').as_posix()}")

    assert is_database_reachable(engine)
    engine.dispose()


def test_unreachable_database_is_detected() -> None:
    engine = create_db_engine("sqlite:////no-such-directory/app.db")

    assert not is_database_reachable(engine)
    engine.dispose()
