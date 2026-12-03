"""Deterministic chart specification (Phase 10).

``ChartSpec`` describes a chart purely in terms of numbers and labels already
present in an ``AnalysisResult`` (``backend.schemas.analysis_response``) — it
is built in ``backend.visualization.builder`` by plain Python, never by an
LLM. No chart ever carries a label, value, or period that was not already
present in the validated, executed query result behind the analysis: the
builder only reshapes existing numbers for a chart library, it never invents
or estimates any of them.

Two shapes cover every chart this phase produces:

- ``chart_type="number"``: a single headline value (one KPI), carried in
  ``value``. ``points`` is empty.
- ``chart_type in ("line", "bar")``: an ordered list of (label, value) pairs,
  carried in ``points``. ``value`` is unset.

When an analysis result cannot honestly support a chart (missing data,
too few points, an unsupported analysis kind), the builder returns ``None``
instead of a spec — never a spec with fabricated or placeholder values.
"""

from typing import Literal

from pydantic import BaseModel, Field, model_validator

ChartType = Literal["number", "line", "bar"]
ValueFormat = Literal["number", "currency", "percent"]


class ChartPoint(BaseModel):
    """One (label, value) pair on a line or bar chart."""

    label: str = Field(description="X-axis / category label, e.g. a period or a group key.")
    value: float


class ChartSpec(BaseModel):
    """A validated, ready-to-render chart description.

    Exactly one of ``value`` (for ``chart_type="number"``) or ``points`` (for
    ``"line"``/``"bar"``, at least one point) is populated, enforced below —
    a chart with neither, or both, would be a builder bug, not valid output.
    """

    chart_type: ChartType
    title: str
    metric_label: str = Field(description="Human-readable name of the measured quantity.")
    value_format: ValueFormat = "number"
    x_label: str | None = None
    y_label: str | None = None
    value: float | None = Field(default=None, description="Set only when chart_type='number'.")
    points: list[ChartPoint] = Field(
        default_factory=list, description="Set only when chart_type is 'line' or 'bar'."
    )

    @model_validator(mode="after")
    def _check_shape(self) -> "ChartSpec":
        if self.chart_type == "number":
            if self.value is None or self.points:
                raise ValueError("chart_type='number' requires 'value' and no 'points'.")
        else:
            if self.value is not None or not self.points:
                raise ValueError(
                    f"chart_type={self.chart_type!r} requires at least one point and no 'value'."
                )
        return self
