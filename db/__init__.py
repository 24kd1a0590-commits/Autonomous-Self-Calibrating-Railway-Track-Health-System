"""Database package for inspection history and defect detection persistence."""

from .database import (
    DEFAULT_DATABASE_URL,
    create_engine_for_url,
    create_session_factory,
    init_db,
)
from .models import Base, DefectDetection, Inspection
from .repository import (
    get_deterioration_analytics,
    get_geospatial_analytics,
    get_inspection_by_id,
    list_inspections,
    save_inspection_record,
    serialize_inspection_detail,
    serialize_inspection_summary,
)

__all__ = [
    "Base",
    "DEFAULT_DATABASE_URL",
    "DefectDetection",
    "Inspection",
    "create_engine_for_url",
    "create_session_factory",
    "get_deterioration_analytics",
    "get_geospatial_analytics",
    "get_inspection_by_id",
    "init_db",
    "list_inspections",
    "save_inspection_record",
    "serialize_inspection_detail",
    "serialize_inspection_summary",
]
