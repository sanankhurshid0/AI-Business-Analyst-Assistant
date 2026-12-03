"""Unit tests for prompt templates."""

import pytest

from backend.llm.base import LLMMessage
from backend.prompts import PromptError, PromptTemplate, get_prompt
from backend.prompts.templates import register


def test_connectivity_prompt_renders_a_system_and_a_user_message() -> None:
    messages = get_prompt("connectivity_check").render(nonce="abc123")

    assert [m.role for m in messages] == ["system", "user"]
    assert "OK" in messages[0].content
    assert "abc123" in messages[1].content
    assert all(isinstance(m, LLMMessage) for m in messages)


def test_a_missing_variable_names_the_prompt_and_the_variable() -> None:
    with pytest.raises(PromptError, match=r"connectivity_check.*nonce"):
        get_prompt("connectivity_check").render()


def test_values_may_contain_braces_and_sql() -> None:
    schema = "TABLE t { id INTEGER }  -- {not_a_variable}"

    messages = get_prompt("sql_generation_preview").render(
        dialect="sqlite", today="2026-08-31", schema=schema, question="Top {n} products?"
    )

    assert schema in messages[0].content
    assert "Top {n} products?" in messages[1].content


def test_the_sql_prompt_forbids_reasoning_and_writes() -> None:
    system = (
        get_prompt("sql_generation_preview")
        .render(dialect="sqlite", today="2026-08-31", schema="S", question="Q")[0]
        .content
    )

    assert "Do not include your reasoning" in system
    assert "Never modify data" in system
    assert "sqlite" in system
    assert "2026-08-31" in system


def test_the_highest_version_is_used_unless_one_is_requested() -> None:
    register(PromptTemplate("greeting", "v1", "sys", "old {name}"))
    register(PromptTemplate("greeting", "v2", "sys", "new {name}"))
    register(PromptTemplate("greeting", "v10", "sys", "newest {name}"))

    assert get_prompt("greeting").render(name="x")[1].content == "newest x"
    assert get_prompt("greeting", "v1").render(name="x")[1].content == "old x"


def test_unknown_prompts_and_versions_are_errors() -> None:
    with pytest.raises(PromptError, match="Unknown prompt"):
        get_prompt("nope")
    with pytest.raises(PromptError, match="no version"):
        get_prompt("connectivity_check", "v99")


def test_intent_extraction_prompt_lists_known_vocabulary_and_the_schema() -> None:
    system, user = get_prompt("intent_extraction").render(
        schema="TABLE sales ...", question="Revenue?"
    )

    assert "revenue, profit" in system.content
    assert "month, year, category" in system.content
    assert "TABLE sales ..." in system.content
    assert user.content == "Question: Revenue?"


def test_sql_generation_prompt_includes_the_query_spec() -> None:
    system, user = get_prompt("sql_generation").render(
        dialect="sqlite",
        today="2026-08-31",
        schema="TABLE sales ...",
        question="Revenue?",
        query_spec='{"metric": "revenue"}',
    )


    assert "sqlite" in system.content
    assert "2026-08-31" in system.content
    assert "TABLE sales ..." in system.content
    assert "Revenue?" in user.content
    assert '{"metric": "revenue"}' in user.content
    assert "root-cause" in system.content.lower()
    assert "time-series" in system.content.lower()

def test_sql_generation_prompt_requires_long_format_comparisons() -> None:
    system = (
        get_prompt("sql_generation")
        .render(
            dialect="sqlite",
            today="2026-08-31",
            schema="S",
            question="Compare June and July revenue",
            query_spec='{"metric": "revenue", "question_type": "comparison"}',
        )[0]
        .content
    )

    assert "one row per" in system.lower()
    assert "shared period column" in system.lower()
    assert "shared metric column" in system.lower()
    assert "do not pivot" in system.lower()
    assert "chronologically" in system.lower()

def test_intent_prompt_supports_multiple_metrics() -> None:
    system, _ = get_prompt("intent_extraction").render(
        schema="TABLE sales ...",
        question="What is our total revenue, total profit, and profit margin?",
    )

    assert "all metrics explicitly requested" in system.content.lower()
    assert "profit_margin" in system.content.lower()
