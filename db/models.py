"""SQLAlchemy ORM models for railway inspection history and defect detections."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Declarative base for persistence models."""


class Inspection(Base):
    """Persisted railway track inspection run metadata, quality, calibration, and assessment."""

    __tablename__ = "inspections"
    __table_args__ = (
        Index("ix_inspections_created_id", "created_at", "id"),
        Index("ix_inspections_risk_created", "risk_level", "created_at"),
        Index("ix_inspections_cond_created", "condition", "created_at"),
        Index("ix_inspections_source_created", "source_type", "created_at"),
        Index("ix_inspections_defect_created", "primary_defect_type", "created_at"),
        Index("ix_inspections_filename", "filename"),
        Index("ix_inspections_geo", "latitude", "longitude"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False, index=True
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)

    # Safe relative image references (e.g. /outputs/live_uploads/..., /outputs/live_inspection/...)
    original_image_path: Mapped[str] = mapped_column(String(512), nullable=False)
    raw_annotated_image_path: Mapped[str] = mapped_column(String(512), nullable=False)
    calibrated_image_path: Mapped[str] = mapped_column(String(512), nullable=False)
    final_result_image_path: Mapped[str] = mapped_column(String(512), nullable=False)

    # Image quality metrics
    quality_before: Mapped[float] = mapped_column(Float, nullable=False)
    quality_after: Mapped[float] = mapped_column(Float, nullable=False)
    quality_gain: Mapped[float] = mapped_column(Float, nullable=False)
    quality_status: Mapped[str] = mapped_column(String(32), nullable=False)

    # Calibration state
    calibration_status: Mapped[str] = mapped_column(String(32), nullable=False)
    calibration_applied: Mapped[bool] = mapped_column(Boolean, nullable=False)
    calibration_reverted: Mapped[bool] = mapped_column(Boolean, nullable=False)
    calibration_method: Mapped[str] = mapped_column(String(255), nullable=False)
    calibration_operations: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    stability_score: Mapped[float] = mapped_column(Float, nullable=False)

    # Detection summary
    defect_count: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    raw_defect_count: Mapped[int] = mapped_column(Integer, nullable=False)
    primary_defect_type: Mapped[str] = mapped_column(String(128), nullable=False)
    top_confidence: Mapped[float] = mapped_column(Float, nullable=False)
    raw_top_confidence: Mapped[float] = mapped_column(Float, nullable=False)

    # Reliability metrics
    reliability_score: Mapped[float] = mapped_column(Float, nullable=False)
    reliability_status: Mapped[str] = mapped_column(String(32), nullable=False)
    is_trustworthy: Mapped[bool] = mapped_column(Boolean, nullable=False, index=True)
    reliability_components: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)

    # Track Health & Decision Support
    thi: Mapped[float] = mapped_column(Float, nullable=False)
    condition: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    risk_level: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    recommendation: Mapped[str] = mapped_column(String(255), nullable=False)
    priority: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")

    # Nullable geolocation fields reserved for future GPS integration (never fabricated)
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True, default=None)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True, default=None)

    detections: Mapped[list["DefectDetection"]] = relationship(
        back_populates="inspection",
        cascade="all, delete-orphan",
        order_by="DefectDetection.id",
    )


class DefectDetection(Base):
    """Individual defect detection belonging to an inspection stage ('raw' or 'calibrated')."""

    __tablename__ = "defect_detections"
    __table_args__ = (
        Index("ix_defects_insp_stage", "inspection_id", "stage"),
        Index("ix_defects_class_stage_insp", "class_name", "stage", "inspection_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    inspection_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("inspections.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    stage: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    class_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    x1: Mapped[float] = mapped_column(Float, nullable=False)
    y1: Mapped[float] = mapped_column(Float, nullable=False)
    x2: Mapped[float] = mapped_column(Float, nullable=False)
    y2: Mapped[float] = mapped_column(Float, nullable=False)

    inspection: Mapped[Inspection] = relationship(back_populates="detections")
