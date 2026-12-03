"""Deterministic chart-spec validation and builders (Phase 10).

See ``backend.schemas.chart`` for ``ChartSpec`` and ``backend.visualization.builder``
for ``build_chart``, the one entry point ``AnalysisService`` calls.
"""

from backend.visualization.builder import build_chart

__all__ = ["build_chart"]
