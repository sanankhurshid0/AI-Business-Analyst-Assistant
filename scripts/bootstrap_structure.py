"""Create the project skeleton: folders, package markers and folder READMEs.

Safe to re-run: existing files are never overwritten.

Usage:
    python scripts/bootstrap_structure.py
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

IMPLEMENTED = "Implemented in Phase 2."


def _planned(phase: int) -> str:
    return f"Planned for Phase {phase}."


# (relative path, description, status, is a Python package)
FOLDERS: list[tuple[str, str, str, bool]] = [
    # Backend packages implemented in Phase 2
    ("backend/api", "HTTP layer: FastAPI routers and request dependencies.", IMPLEMENTED, True),
    ("backend/config", "Environment-driven application settings.", IMPLEMENTED, True),
    ("backend/core", "Cross-cutting building blocks: exceptions and logging.", IMPLEMENTED, True),
    ("backend/middleware", "Request context and unified error handling.", IMPLEMENTED, True),
    ("backend/schemas", "Pydantic schemas for API requests and responses.", IMPLEMENTED, True),
    # Backend packages that arrive in later phases
    ("backend/database", "Engines, migrations, seeding, read-only executor.", _planned(3), True),
    ("backend/models", "SQLAlchemy ORM models for the retail schema.", _planned(3), True),
    ("backend/repositories", "Schema inspector and conversation state store.", _planned(4), True),
    ("backend/services", "Application services used by the API layer.", _planned(4), True),
    ("backend/llm", "Provider-agnostic LLM gateway (Gemini, Ollama).", _planned(6), True),
    ("backend/agents", "Explicit pipeline stages and the chat orchestrator.", _planned(7), True),
    ("backend/prompts", "Versioned prompt templates.", _planned(7), True),
    ("backend/sql_safety", "SQLGlot-based validation of generated SQL.", _planned(8), True),
    ("backend/analysis", "Deterministic metrics and root-cause analysis.", _planned(9), True),
    ("backend/visualization", "Chart spec validation and Plotly builders.", _planned(10), True),
    ("backend/utils", "Small shared helpers, added when a phase needs one.", _planned(3), True),
    # Non-package folders
    ("frontend", "React + Vite + TypeScript user interface.", _planned(5), False),
    ("datasets", "Seed data generator and dataset documentation.", _planned(3), False),
    ("evaluation", "Evaluation questions, runner and scorecard.", _planned(13), False),
    ("docker", "Dockerfiles and docker-compose configuration.", _planned(15), False),
    # Test folders
    ("tests", "Test suite. Run everything with `pytest`.", IMPLEMENTED, False),
    ("tests/unit", "Fast tests for individual modules.", IMPLEMENTED, False),
    ("tests/api", "HTTP-level tests using FastAPI's TestClient.", IMPLEMENTED, False),
    ("tests/integration", "Cross-layer tests, including the database.", _planned(4), False),
    ("tests/sql_safety", "Security test matrix for the SQL validator.", _planned(8), False),
    ("tests/e2e", "Basic end-to-end tests.", _planned(14), False),
]


def _write_if_missing(path: Path, content: str) -> bool:
    if path.exists():
        return False
    path.write_text(content, encoding="utf-8")
    return True


def main() -> None:
    created = 0
    for relative, description, status, is_package in FOLDERS:
        folder = ROOT / relative
        folder.mkdir(parents=True, exist_ok=True)
        readme = f"# {relative}\n\n{description}\n\n**Status:** {status}\n"
        created += _write_if_missing(folder / "README.md", readme)
        if is_package:
            created += _write_if_missing(folder / "__init__.py", f'"""{description}"""\n')
    print(f"Created {created} file(s). Existing files were left untouched.")


if __name__ == "__main__":
    main()
