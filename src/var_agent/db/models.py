"""SQLAlchemy ORM models.

Persistence is deliberately thin: each analyzed incident is stored as one
row with the full `Incident` and `Decision` payloads as JSON, plus a few
indexed columns for listing/filtering. This project does not need a
normalized relational schema — the JSON payloads *are* the source of truth
(they're already validated Pydantic models before they ever reach this
layer), and SQLite's JSON support is enough to browse history locally.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class DecisionRecord(Base):
    __tablename__ = "decisions"

    decision_id: Mapped[str] = mapped_column(String, primary_key=True)
    incident_id: Mapped[str] = mapped_column(String, index=True)
    outcome: Mapped[str] = mapped_column(String, index=True)
    confidence: Mapped[float] = mapped_column(Float)
    passed_critic: Mapped[bool] = mapped_column(default=True)
    incident_json: Mapped[dict] = mapped_column(JSON)
    decision_json: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True
    )
