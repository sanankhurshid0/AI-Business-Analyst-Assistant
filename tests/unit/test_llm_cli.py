"""Unit tests for the ``python -m backend.llm`` command line."""

import pytest
from sqlalchemy import Engine

from backend.config import get_settings
from backend.llm.__main__ import main
from backend.llm.base import StructuredResponse, TokenUsage
from backend.llm.errors import LLMConfigurationError
from backend.schemas.query_spec import QuerySpec
from backend.schemas.sql_generation import SqlGeneration
from tests.fakes import ScriptedProvider, reply


def test_status_succeeds_for_a_configured_provider(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["status"], provider=ScriptedProvider(name="gemini", model="m"))

    assert code == 0
    assert "provider=gemini model=m configured=True" in capsys.readouterr().out


def test_status_fails_and_explains_when_unconfigured(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["status"])

    out = capsys.readouterr().out
    assert code == 1
    assert "configured=False" in out
    assert "GEMINI_API_KEY" in out


def test_check_prints_the_model_reply(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["check"], provider=ScriptedProvider([reply("OK")]))

    assert code == 0
    assert "scripted/test-model: 'OK'" in capsys.readouterr().out


def test_ask_prints_the_answer_and_usage(capsys: pytest.CaptureFixture[str]) -> None:
    provider = ScriptedProvider([reply("Bonjour", usage=TokenUsage(3, 4))])

    code = main(["ask", "Say hello in French"], provider=provider)

    captured = capsys.readouterr()
    assert code == 0
    assert captured.out.strip() == "Bonjour"
    assert "7 tokens" in captured.err
    assert provider.received[0][0].content == "Say hello in French"


def test_ask_can_stream(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["ask", "--stream", "Hi"], provider=ScriptedProvider(streams=[["Hel", "lo"]]))

    assert code == 0
    assert capsys.readouterr().out.strip() == "Hello"


def test_errors_are_printed_and_return_a_failure_code(capsys: pytest.CaptureFixture[str]) -> None:
    provider = ScriptedProvider([LLMConfigurationError("API key rejected")])

    code = main(["check"], provider=provider)

    assert code == 1
    assert "Error [llm_not_configured]: API key rejected" in capsys.readouterr().err


def test_intent_sends_the_real_schema_and_prints_the_structured_intent(
    seeded_engine: Engine, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("DATABASE_URL", seeded_engine.url.render_as_string(hide_password=False))
    get_settings.cache_clear()
    spec = QuerySpec(metric="revenue", dimensions=["region"])
    provider = ScriptedProvider(
        [StructuredResponse(data=spec, provider="scripted", model="test-model")]
    )

    code = main(["intent", "Revenue by region"], provider=provider)
    get_settings.cache_clear()

    out = capsys.readouterr().out
    assert code == 0
    assert '"metric": "revenue"' in out
    system, user = provider.received[0]
    assert "TABLE regions" in system.content
    assert "Revenue by region" in user.content


def test_sql_runs_intent_then_sql_generation_and_prints_the_combined_result(
    seeded_engine: Engine, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("DATABASE_URL", seeded_engine.url.render_as_string(hide_password=False))
    get_settings.cache_clear()
    spec = QuerySpec(metric="revenue", dimensions=[], assumptions=["Assumed all regions"])
    proposal = SqlGeneration(
        sql="SELECT name FROM regions",
        assumptions=["Ordered alphabetically"],
        explanation="Lists regions.",
    )
    provider = ScriptedProvider(
        [
            StructuredResponse(data=spec, provider="scripted", model="test-model"),
            StructuredResponse(data=proposal, provider="scripted", model="test-model"),
        ]
    )

    code = main(["sql", "List the regions"], provider=provider)
    get_settings.cache_clear()

    out = capsys.readouterr().out
    assert code == 0
    assert '"sql": "SELECT name FROM regions"' in out
    assert '"Assumed all regions"' in out
    assert '"Ordered alphabetically"' in out
    intent_system, intent_user = provider.received[0]
    sql_system, sql_user = provider.received[1]
    assert "TABLE regions" in intent_system.content
    assert "List the regions" in intent_user.content
    assert "TABLE regions" in sql_system.content
    assert "REFERENCES regions(region_id)" in sql_system.content
    assert "sqlite" in sql_system.content
    assert "List the regions" in sql_user.content
    assert "revenue" in sql_user.content
