"""Tests for the Phase 11B dashboard request/response schemas."""

import pytest
from pydantic import ValidationError

from backend.schemas.dashboard import (
    NAME_MAX_LENGTH,
    QUESTION_MAX_LENGTH,
    TITLE_MAX_LENGTH,
    DashboardCreate,
    DashboardRename,
    WidgetCreate,
    WidgetUpdate,
)


def test_dashboard_create_strips_surrounding_whitespace() -> None:
    assert DashboardCreate(name="  Sales overview  ").name == "Sales overview"


@pytest.mark.parametrize("name", ["", "   ", "\t\n"])
def test_dashboard_create_rejects_empty_or_whitespace_only_name(name: str) -> None:
    with pytest.raises(ValidationError):
        DashboardCreate(name=name)


def test_dashboard_create_rejects_a_name_over_the_limit() -> None:
    with pytest.raises(ValidationError):
        DashboardCreate(name="x" * (NAME_MAX_LENGTH + 1))


def test_dashboard_create_accepts_a_name_at_exactly_the_limit() -> None:
    assert len(DashboardCreate(name="x" * NAME_MAX_LENGTH).name) == NAME_MAX_LENGTH


def test_dashboard_rename_rejects_whitespace_only() -> None:
    with pytest.raises(ValidationError):
        DashboardRename(name="   ")


def test_widget_create_strips_and_accepts_title_and_question() -> None:
    widget = WidgetCreate(title="  Revenue  ", question="  Total revenue this month  ")
    assert widget.title == "Revenue"
    assert widget.question == "Total revenue this month"


@pytest.mark.parametrize("title", ["", "   "])
def test_widget_create_rejects_an_empty_or_whitespace_only_title(title: str) -> None:
    with pytest.raises(ValidationError):
        WidgetCreate(title=title, question="Total revenue")


@pytest.mark.parametrize("question", ["", "  \n "])
def test_widget_create_rejects_an_empty_or_whitespace_only_question(question: str) -> None:
    with pytest.raises(ValidationError):
        WidgetCreate(title="Revenue", question=question)


def test_widget_create_rejects_a_title_over_the_limit() -> None:
    with pytest.raises(ValidationError):
        WidgetCreate(title="x" * (TITLE_MAX_LENGTH + 1), question="Total revenue")


def test_widget_create_rejects_a_question_over_the_limit() -> None:
    with pytest.raises(ValidationError):
        WidgetCreate(title="Revenue", question="x" * (QUESTION_MAX_LENGTH + 1))


def test_widget_create_accepts_values_at_exactly_the_limits() -> None:
    widget = WidgetCreate(title="x" * TITLE_MAX_LENGTH, question="y" * QUESTION_MAX_LENGTH)
    assert len(widget.title) == TITLE_MAX_LENGTH
    assert len(widget.question) == QUESTION_MAX_LENGTH


def test_widget_update_rejects_an_update_with_nothing_to_change() -> None:
    with pytest.raises(ValidationError):
        WidgetUpdate()


def test_widget_update_accepts_only_a_position_change() -> None:
    update = WidgetUpdate(position=2)
    assert update.title is None
    assert update.question is None
    assert update.position == 2


def test_widget_update_rejects_a_negative_position() -> None:
    with pytest.raises(ValidationError):
        WidgetUpdate(position=-1)


def test_widget_update_rejects_an_explicitly_empty_title() -> None:
    with pytest.raises(ValidationError):
        WidgetUpdate(title="   ")


def test_widget_update_rejects_an_explicitly_empty_question() -> None:
    with pytest.raises(ValidationError):
        WidgetUpdate(question="")


def test_widget_update_strips_a_given_title() -> None:
    assert WidgetUpdate(title="  New title  ").title == "New title"
