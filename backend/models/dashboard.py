"""ORM models for saved dashboards (Phase 11, Step 11A).

A dashboard is a named, ordered list of saved questions — nothing else.
Opening a dashboard re-runs every widget's ``question`` through the existing
``POST /api/v1/analysis/execute`` pipeline (Phase 8 SQL safety, Phase 9
analyzers, Phase 10 chart building) each time it is viewed; no analysis
result, chart, or query row is ever stored here. See ``docs/dashboards.md``
for the full design.

This application has no authentication or per-user concept (see
``backend/config/settings.py``): a dashboard is a shared, single-tenant
record, not a private one. These models intentionally carry no owner/user
column.
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.models.base import Base


class Dashboard(Base):
    """A named collection of saved questions, rendered as widgets."""

    __tablename__ = "dashboards"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    widgets: Mapped[list["DashboardWidget"]] = relationship(
        back_populates="dashboard",
        cascade="all, delete-orphan",
        order_by="DashboardWidget.position",
    )


class DashboardWidget(Base):
    """One saved question on a dashboard, re-run live each time the dashboard opens.

    ``position`` is a plain, service-managed ordering integer (0-based,
    unique within a dashboard by convention but not DB-enforced, since
    reordering means renumbering several rows and a DB-level unique
    constraint would have to be deferred mid-transaction). It exists from
    Step 11A onward so a future reordering feature needs no schema change,
    even though Phase 11 itself only exposes a fixed, single-column list.
    """

    __tablename__ = "dashboard_widgets"

    id: Mapped[int] = mapped_column(primary_key=True)
    dashboard_id: Mapped[int] = mapped_column(
        ForeignKey("dashboards.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(120))
    question: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    dashboard: Mapped[Dashboard] = relationship(back_populates="widgets")
