import hashlib
import logging
import math
import os
import re
import shutil
import threading
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, time as dt_time, timezone
from pathlib import Path
from typing import Annotated, Optional
from fastapi import FastAPI, File, UploadFile, HTTPException, Form, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from PIL import Image, UnidentifiedImageError
from sqlalchemy.exc import SQLAlchemyError

# Import existing pipeline function, detector, and database persistence layer
from main import run_pipeline, DEFAULT_MODEL
from algorithms.track_detector import TrackDetector
from db import (
    get_deterioration_analytics,
    get_geospatial_analytics,
    get_inspection_by_id,
    init_db,
    list_inspections,
    save_inspection_record,
    serialize_inspection_detail,
    serialize_inspection_summary,
)

logger = logging.getLogger("railway_api")

ROOT = Path(__file__).resolve().parent
DATASETS_DIR = ROOT / "datasets" / "railway_dataset" / "test" / "images"
OUTPUTS_DIR = ROOT / "outputs"
UPLOADS_DIR = OUTPUTS_DIR / "live_uploads"
LIVE_INSPECT_DIR = OUTPUTS_DIR / "live_inspection"

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png"}
ALLOWED_PIL_FORMATS = {"JPEG", "PNG"}
MAX_UPLOAD_MB = max(1, int(os.getenv("MAX_UPLOAD_MB", "15")))
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
API_HOST = os.getenv("API_HOST", "127.0.0.1")
API_PORT = int(os.getenv("API_PORT", "8000"))
API_RELOAD = os.getenv("API_RELOAD", "true").lower() == "true"
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")

_raw_cors = os.getenv(
    "CORS_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173",
)
CORS_ORIGINS = [origin.strip() for origin in _raw_cors.split(",") if origin.strip()]
CORS_ALLOW_CREDENTIALS = (
    os.getenv("CORS_ALLOW_CREDENTIALS", "false").lower() == "true"
    and "*" not in CORS_ORIGINS
)

# Ensure directories exist
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
LIVE_INSPECT_DIR.mkdir(parents=True, exist_ok=True)

_detector_init_lock = threading.Lock()
_db_init_lock = threading.Lock()
_test_images_cache_lock = threading.Lock()
_test_images_cache: tuple[Optional[int], list[str]] = (None, [])


def resolve_base_url(request: Request) -> str:
    """Returns configured public base URL or derives it from the incoming request."""
    if PUBLIC_BASE_URL:
        return PUBLIC_BASE_URL
    return str(request.base_url).rstrip("/")


def _sanitize_filename(filename: str, fallback_ext: str = ".jpg") -> str:
    """Strips directory parts and unsafe characters from user-supplied filenames."""
    base_name = Path(filename).name
    stem = re.sub(r"[^A-Za-z0-9._-]", "_", Path(base_name).stem).strip("._") or "upload"
    ext = Path(base_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        ext = fallback_ext
    return f"{stem[:80]}{ext}"


def _resolve_dataset_image(test_image: str) -> Path:
    """Safely resolves a dataset filename within DATASETS_DIR without path traversal."""
    cleaned = test_image.strip()
    if not cleaned or Path(cleaned).name != cleaned or "/" in cleaned or "\\" in cleaned:
        raise HTTPException(status_code=400, detail="Invalid test_image filename.")

    dataset_root = DATASETS_DIR.resolve()
    candidate = (dataset_root / cleaned).resolve()
    if not candidate.is_relative_to(dataset_root):
        raise HTTPException(status_code=400, detail="Invalid test_image path.")
    if candidate.suffix.lower() not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Unsupported test_image file type.")
    if not candidate.is_file():
        raise HTTPException(status_code=404, detail=f"Test image '{cleaned}' not found in dataset.")
    return candidate


def _save_and_validate_upload(upload: UploadFile, dest_path: Path) -> None:
    """Streams an uploaded image to disk with size bounds and PIL header verification."""
    total_bytes = 0
    try:
        with open(dest_path, "wb") as buffer:
            while True:
                chunk = upload.file.read(1024 * 1024)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Uploaded image exceeds maximum allowed size of {MAX_UPLOAD_MB} MB.",
                    )
                buffer.write(chunk)

        if total_bytes == 0:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")

        with Image.open(dest_path) as img:
            img_format = (img.format or "").upper()
            img.verify()
        if img_format not in ALLOWED_PIL_FORMATS:
            raise HTTPException(
                status_code=400,
                detail="Uploaded file is not a valid JPEG or PNG image.",
            )
    except HTTPException:
        dest_path.unlink(missing_ok=True)
        raise
    except (UnidentifiedImageError, OSError):
        dest_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=400,
            detail="Uploaded file is corrupted or not a valid JPEG/PNG image.",
        )
    except Exception:
        dest_path.unlink(missing_ok=True)
        logger.exception("Unexpected error saving upload %s", dest_path.name)
        raise HTTPException(status_code=500, detail="Failed to process uploaded image.")


def _save_deduplicated_upload(
    upload: UploadFile,
    dest_dir: Path,
    file_ext: str,
) -> tuple[Path, bool]:
    """
    Streams an uploaded image to a staging path while validating size, PIL format, and SHA-256.
    Reuses an existing file in dest_dir when identical bytes were already uploaded.
    Returns (resolved_path, was_newly_created).
    """
    dest_dir.mkdir(parents=True, exist_ok=True)
    staging_path = dest_dir / f".staging_{uuid.uuid4().hex}{file_ext}"
    hasher = hashlib.sha256()
    total_bytes = 0

    try:
        with open(staging_path, "wb") as buffer:
            while True:
                chunk = upload.file.read(1024 * 1024)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Uploaded image exceeds maximum allowed size of {MAX_UPLOAD_MB} MB.",
                    )
                hasher.update(chunk)
                buffer.write(chunk)

        if total_bytes == 0:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")

        with Image.open(staging_path) as img:
            img_format = (img.format or "").upper()
            img.verify()
        if img_format not in ALLOWED_PIL_FORMATS:
            raise HTTPException(
                status_code=400,
                detail="Uploaded file is not a valid JPEG or PNG image.",
            )

        dedup_path = dest_dir / f"upload_{hasher.hexdigest()[:16]}{file_ext}"
        if dedup_path.exists():
            staging_path.unlink(missing_ok=True)
            return dedup_path, False

        os.replace(staging_path, dedup_path)
        return dedup_path, True
    except HTTPException:
        staging_path.unlink(missing_ok=True)
        raise
    except (UnidentifiedImageError, OSError):
        staging_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=400,
            detail="Uploaded file is corrupted or not a valid JPEG/PNG image.",
        )
    except Exception:
        staging_path.unlink(missing_ok=True)
        logger.exception("Unexpected error saving deduplicated upload")
        raise HTTPException(status_code=500, detail="Failed to process uploaded image.")


def _parse_optional_coordinates(
    latitude: Optional[str],
    longitude: Optional[str],
) -> tuple[Optional[float], Optional[float]]:
    """Validates optional GPS coordinates: latitude in [-90, 90], longitude in [-180, 180]."""
    raw_lat = "" if latitude is None else str(latitude).strip()
    raw_lon = "" if longitude is None else str(longitude).strip()

    if not raw_lat and not raw_lon:
        return None, None
    if bool(raw_lat) != bool(raw_lon):
        raise HTTPException(
            status_code=400,
            detail="Both latitude and longitude must be provided together.",
        )

    try:
        lat_val = float(raw_lat)
        lon_val = float(raw_lon)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid GPS coordinates. Latitude and longitude must be numeric values.",
        )

    if not math.isfinite(lat_val) or not math.isfinite(lon_val):
        raise HTTPException(
            status_code=400,
            detail="Invalid GPS coordinates. Non-finite values are not allowed.",
        )
    if not (-90.0 <= lat_val <= 90.0):
        raise HTTPException(
            status_code=400,
            detail="Invalid latitude. Must be between -90 and 90 degrees.",
        )
    if not (-180.0 <= lon_val <= 180.0):
        raise HTTPException(
            status_code=400,
            detail="Invalid longitude. Must be between -180 and 180 degrees.",
        )

    return lat_val, lon_val


def _parse_date_filter(value: Optional[str], end_of_day: bool = False) -> Optional[datetime]:
    """Parses YYYY-MM-DD or ISO-8601 timestamps into UTC-aware datetimes."""
    if value is None or not value.strip():
        return None
    raw = value.strip()
    try:
        if len(raw) == 10 and re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
            parsed_date = datetime.strptime(raw, "%Y-%m-%d").date()
            boundary = dt_time.max if end_of_day else dt_time.min
            return datetime.combine(parsed_date, boundary, tzinfo=timezone.utc)
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        else:
            dt = dt.astimezone(timezone.utc)
        return dt
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid date filter '{raw}'. Expected YYYY-MM-DD or ISO-8601 format.",
        )


def _format_defects(detections: list) -> list:
    """Formats detector bounding box records consistently for API consumers."""
    formatted = []
    for d in detections:
        bbox = d.get("bbox_xyxy", [0, 0, 0, 0])
        formatted.append({
            "class": d.get("class_name", "defect"),
            "confidence": float(d.get("confidence", 0.0)),
            "bounding_box": {
                "x1": round(float(bbox[0]), 1),
                "y1": round(float(bbox[1]), 1),
                "x2": round(float(bbox[2]), 1),
                "y2": round(float(bbox[3]), 1),
            },
        })
    return formatted


def get_cached_detector(app_instance: FastAPI) -> TrackDetector:
    """Returns cached singleton TrackDetector, loading weights once on first use if needed."""
    detector = getattr(app_instance.state, "detector", None)
    if detector is None:
        with _detector_init_lock:
            detector = getattr(app_instance.state, "detector", None)
            if detector is None:
                detector = TrackDetector(model_path=str(DEFAULT_MODEL))
                app_instance.state.detector = detector
    return detector


def get_db_session_factory(app_instance: FastAPI):
    """Initializes and returns the SQLAlchemy session factory cached on app.state."""
    factory = getattr(app_instance.state, "db_session_factory", None)
    if factory is None:
        with _db_init_lock:
            factory = getattr(app_instance.state, "db_session_factory", None)
            if factory is None:
                engine, factory = init_db()
                app_instance.state.db_engine = engine
                app_instance.state.db_session_factory = factory
    return factory


@asynccontextmanager
async def lifespan(app_instance: FastAPI):
    """Preloads YOLO model weights and initializes SQLite database at FastAPI startup."""
    get_cached_detector(app_instance)
    try:
        get_db_session_factory(app_instance)
    except Exception:
        logger.exception("Database initialization failed during startup; inference will continue.")
    yield
    app_instance.state.detector = None
    engine = getattr(app_instance.state, "db_engine", None)
    if engine is not None:
        engine.dispose()
    app_instance.state.db_engine = None
    app_instance.state.db_session_factory = None


app = FastAPI(
    title="Autonomous Railway Track Health Intelligence API",
    description="Backend API running self-validating computer vision inspection pipeline",
    version="1.0.0",
    lifespan=lifespan,
)

# Enable CORS for React Vite frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=CORS_ALLOW_CREDENTIALS,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

# Mount static files to serve generated output images & dataset images
app.mount("/outputs", StaticFiles(directory=str(OUTPUTS_DIR)), name="outputs")
if (ROOT / "datasets").exists():
    app.mount("/datasets", StaticFiles(directory=str(ROOT / "datasets")), name="datasets")


@app.get("/api/health")
@app.get("/health")
def health_check():
    return {
        "status": "online",
        "system": "Autonomous Self-Calibrating Railway Track Health Intelligence System",
        "timestamp": time.time()
    }


@app.get("/api/test-images")
@app.get("/test-images")
def get_test_images(request: Request):
    """Returns list of available test images from dataset directory (mtime-cached)."""
    if not DATASETS_DIR.exists():
        return {"images": []}

    global _test_images_cache
    dir_mtime_ns = DATASETS_DIR.stat().st_mtime_ns
    cached_mtime, cached_files = _test_images_cache
    if cached_mtime != dir_mtime_ns:
        with _test_images_cache_lock:
            cached_mtime, cached_files = _test_images_cache
            if cached_mtime != dir_mtime_ns:
                cached_files = sorted([
                    f.name for f in DATASETS_DIR.iterdir()
                    if f.is_file() and f.suffix.lower() in ALLOWED_EXTENSIONS
                ])
                _test_images_cache = (dir_mtime_ns, cached_files)

    base_url = resolve_base_url(request)
    items = [
        {
            "id": img_name,
            "filename": img_name,
            "url": f"{base_url}/datasets/railway_dataset/test/images/{img_name}",
            "shortName": img_name.split('.')[0][:20],
        }
        for img_name in cached_files
    ]
    return {"images": items}


@app.post("/api/inspect")
@app.post("/predict")
async def inspect_image(
    request: Request,
    file: Optional[UploadFile] = File(None),
    test_image: Optional[str] = Form(None),
    latitude: Annotated[Optional[str], Form()] = None,
    longitude: Annotated[Optional[str], Form()] = None,
):
    """
    Receives an uploaded image or test_image filename from datasets plus optional GPS coordinates,
    runs the self-calibration, YOLO defect detection, reliability evaluation,
    and decision support pipeline, returning real inspection results.
    """
    parsed_lat, parsed_lon = _parse_optional_coordinates(latitude, longitude)

    headers = getattr(request, "headers", None)
    content_length = headers.get("content-length") if headers else None
    if content_length and str(content_length).isdigit():
        if int(content_length) > MAX_UPLOAD_BYTES + 1024 * 1024:
            raise HTTPException(
                status_code=413,
                detail=f"Uploaded payload exceeds maximum allowed image size of {MAX_UPLOAD_MB} MB.",
            )

    upload_file_path = None
    created_upload_file = False
    original_rel_path = ""
    original_filename = "test_image.jpg"
    source_type = "upload"

    try:
        if file is not None and file.filename:
            source_type = "upload"
            file_ext = Path(file.filename).suffix.lower()
            if file_ext not in ALLOWED_EXTENSIONS:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid file type '{file_ext}'. Allowed formats: JPG, JPEG, PNG."
                )

            original_filename = _sanitize_filename(file.filename, fallback_ext=file_ext)
            upload_file_path, created_upload_file = await run_in_threadpool(
                _save_deduplicated_upload,
                file,
                UPLOADS_DIR,
                file_ext,
            )
            original_rel_path = f"/outputs/live_uploads/{upload_file_path.name}"

        elif test_image:
            source_type = "dataset"
            target_path = _resolve_dataset_image(test_image)
            original_filename = target_path.name
            upload_file_path = target_path
            original_rel_path = f"/datasets/railway_dataset/test/images/{target_path.name}"
        else:
            raise HTTPException(
                status_code=400,
                detail="No image provided. Upload a file or specify a valid test_image."
            )
    finally:
        if file is not None:
            await file.close()

    # Create isolated output directory per inspection run to prevent cache collision
    run_id = f"run_{int(time.time())}_{uuid.uuid4().hex[:6]}"
    run_output_dir = LIVE_INSPECT_DIR / run_id
    run_output_dir.mkdir(parents=True, exist_ok=True)

    # Run existing Python pipeline using startup-cached TrackDetector in threadpool
    try:
        detector = get_cached_detector(request.app)
        report = await run_in_threadpool(
            run_pipeline,
            image_path=upload_file_path,
            model_path=DEFAULT_MODEL,
            output_dir=run_output_dir,
            detector=detector,
        )
    except HTTPException:
        shutil.rmtree(run_output_dir, ignore_errors=True)
        raise
    except ValueError as e:
        shutil.rmtree(run_output_dir, ignore_errors=True)
        if created_upload_file and upload_file_path is not None:
            upload_file_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        shutil.rmtree(run_output_dir, ignore_errors=True)
        if created_upload_file and upload_file_path is not None:
            upload_file_path.unlink(missing_ok=True)
        logger.exception("Inspection pipeline failure for run %s", run_id)
        raise HTTPException(
            status_code=500,
            detail="Inspection pipeline failed while processing the image."
        )

    # Parse metrics
    q_before = float(report["image_quality"]["before"])
    q_after = float(report["image_quality"]["after"])
    q_gain = round(q_after - q_before, 2)
    
    stability = float(report["calibration"]["stability_score"])
    detections = report.get("detections", [])
    raw_detections = report.get("raw_detections", [])
    defect_count = len(detections)
    raw_defect_count = len(raw_detections)
    defect_type = detections[0]["class_name"] if defect_count > 0 else "None"
    confidence = float(detections[0]["confidence"]) if defect_count > 0 else 0.0
    raw_confidence = float(raw_detections[0]["confidence"]) if raw_defect_count > 0 else 0.0

    reliability = float(report["inspection_reliability"]["reliability_score"])
    reliability_status = report["inspection_reliability"]["reliability_status"]
    is_trustworthy = bool(report["inspection_reliability"]["is_trustworthy"])

    health = report["health_assessment"]
    decision = report["decision_support"]

    calib_ops = report["calibration"].get("operations", [])
    calibration_applied = report["calibration"].get("improved", False) and len(calib_ops) > 0 and not any("None" in op or "Reverted" in op for op in calib_ops)
    calibration_reverted = any("Reverted" in op for op in calib_ops)
    if calibration_applied:
        calib_method = ", ".join(calib_ops)
    elif calibration_reverted:
        calib_method = ", ".join(calib_ops)
    else:
        calib_method = "Calibration not required (Quality optimal)"

    base_url = resolve_base_url(request)

    # Format bounding boxes lists
    formatted_defects = _format_defects(detections)
    formatted_raw_defects = _format_defects(raw_detections)

    relative_paths = {
        "original": original_rel_path,
        "raw_annotated": f"/outputs/live_inspection/{run_id}/raw_inspection_result.jpg",
        "calibrated": f"/outputs/live_inspection/{run_id}/calibrated_image.jpg",
        "annotated": f"/outputs/live_inspection/{run_id}/final_inspection_result.jpg",
    }

    original_url = f"{base_url}{relative_paths['original']}"
    raw_annotated_url = f"{base_url}{relative_paths['raw_annotated']}"
    calibrated_url = f"{base_url}{relative_paths['calibrated']}"
    annotated_url = f"{base_url}{relative_paths['annotated']}"

    response_payload = {
        "success": True,
        "id": run_id,
        "filename": original_filename,
        "image": original_filename,
        "shortName": original_filename.split('.')[0][:20],
        "source_type": source_type,
        
        "original_image": original_url,
        "raw_annotated_image": raw_annotated_url,
        "calibrated_image": calibrated_url,
        "annotated_image": annotated_url,

        "raw_detection": {
            "detected": raw_defect_count > 0,
            "defect_count": raw_defect_count,
            "confidence": raw_confidence,
            "defects": formatted_raw_defects
        },

        "detection": {
            "detected": defect_count > 0,
            "defect_count": defect_count,
            "defects": formatted_defects
        },

        "image_quality": {
            "score": q_after,
            "score_before": q_before,
            "gain": q_gain,
            "status": report["image_quality"].get("status", "GOOD")
        },

        "calibration": {
            "applied": calibration_applied,
            "reverted": calibration_reverted,
            "method": calib_method,
            "improvement": q_gain,
            "operations": calib_ops,
            "stability_score": stability
        },

        "reliability": {
            "score": reliability,
            "status": reliability_status,
            "is_trustworthy": is_trustworthy,
            "confidence": confidence
        },

        "quality_before": q_before,
        "quality_after": q_after,
        "quality_gain": q_gain,
        "stability": stability,
        "stability_pct": round(stability * 100, 1),
        "defects": defect_count,
        "defect_type": defect_type,
        "confidence": confidence,
        "reliability_status": reliability_status,
        "is_trustworthy": is_trustworthy,
        "thi": float(health["thi"]),
        "condition": str(health["condition"]),
        "risk_level": str(health["risk_level"]),
        "recommendation": str(decision["recommendation"]),
        "priority": str(decision["priority"]),
        "reason": str(decision.get("reason", "")),
        "calibration_operations": calib_ops,
        "components": report["inspection_reliability"].get("components", {}),
        "latitude": parsed_lat,
        "longitude": parsed_lon,
        "image_urls": {
            "original": original_url,
            "raw_annotated": raw_annotated_url,
            "calibrated": calibrated_url,
            "annotated": annotated_url
        }
    }

    # Persist successful inspection without breaking inference output if DB fails
    try:
        session_factory = get_db_session_factory(request.app)
        created_at_iso = await run_in_threadpool(
            save_inspection_record,
            session_factory,
            response_payload,
            source_type,
            relative_paths,
        )
        response_payload["persisted"] = True
        response_payload["created_at"] = created_at_iso
    except Exception:
        logger.exception("Failed to persist inspection %s to database", run_id)
        response_payload["persisted"] = False

    return response_payload


@app.get("/api/inspections")
async def get_inspections(
    request: Request,
    limit: Annotated[int, Query(ge=1, le=200)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    condition: Annotated[Optional[str], Query()] = None,
    risk_level: Annotated[Optional[str], Query()] = None,
    source_type: Annotated[Optional[str], Query()] = None,
    trustworthy: Annotated[Optional[bool], Query()] = None,
    defect_type: Annotated[Optional[str], Query()] = None,
    date_from: Annotated[Optional[str], Query()] = None,
    date_to: Annotated[Optional[str], Query()] = None,
    has_location: Annotated[Optional[bool], Query()] = None,
    include_summary: Annotated[bool, Query()] = True,
):
    """Returns paginated persisted inspection summaries ordered newest-first."""
    parsed_from = _parse_date_filter(date_from, end_of_day=False)
    parsed_to = _parse_date_filter(date_to, end_of_day=True)
    if parsed_from is not None and parsed_to is not None and parsed_from > parsed_to:
        raise HTTPException(status_code=400, detail="date_from cannot be later than date_to.")

    try:
        session_factory = get_db_session_factory(request.app)
        records, total, summary = await run_in_threadpool(
            list_inspections,
            session_factory,
            limit=limit,
            offset=offset,
            condition=condition,
            risk_level=risk_level,
            source_type=source_type,
            trustworthy=trustworthy,
            defect_type=defect_type,
            date_from=parsed_from,
            date_to=parsed_to,
            has_location=has_location,
            include_summary=include_summary,
        )
    except HTTPException:
        raise
    except SQLAlchemyError:
        logger.exception("Database error while listing inspection history")
        raise HTTPException(status_code=503, detail="Database temporarily unavailable while listing inspection history.")
    except Exception:
        logger.exception("Failed to list inspection history")
        raise HTTPException(status_code=500, detail="Failed to retrieve inspection history.")

    base_url = resolve_base_url(request)
    payload = {
        "total": total,
        "limit": limit,
        "offset": offset,
        "inspections": [serialize_inspection_summary(r, base_url) for r in records],
    }
    if summary is not None:
        payload["summary"] = summary
    return payload


@app.get("/api/inspections/geospatial")
async def get_geospatial_inspections(
    request: Request,
    condition: Annotated[Optional[str], Query()] = None,
    risk_level: Annotated[Optional[str], Query()] = None,
    source_type: Annotated[Optional[str], Query()] = None,
    defect_type: Annotated[Optional[str], Query()] = None,
    date_from: Annotated[Optional[str], Query()] = None,
    date_to: Annotated[Optional[str], Query()] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
):
    """Returns geotagged inspection markers, spatial area distributions, and defect hotspots."""
    parsed_from = _parse_date_filter(date_from, end_of_day=False)
    parsed_to = _parse_date_filter(date_to, end_of_day=True)
    if parsed_from is not None and parsed_to is not None and parsed_from > parsed_to:
        raise HTTPException(status_code=400, detail="date_from cannot be later than date_to.")

    base_url = resolve_base_url(request)
    try:
        session_factory = get_db_session_factory(request.app)
        return await run_in_threadpool(
            get_geospatial_analytics,
            session_factory,
            base_url=base_url,
            condition=condition,
            risk_level=risk_level,
            source_type=source_type,
            defect_type=defect_type,
            date_from=parsed_from,
            date_to=parsed_to,
            limit=limit,
        )
    except HTTPException:
        raise
    except SQLAlchemyError:
        logger.exception("Database error while fetching geospatial inspection intelligence")
        raise HTTPException(status_code=503, detail="Database temporarily unavailable while loading geospatial data.")
    except Exception:
        logger.exception("Failed to fetch geospatial inspection intelligence")
        raise HTTPException(status_code=500, detail="Failed to retrieve geospatial inspection data.")


@app.get("/api/inspections/deterioration")
async def get_deterioration_intelligence(
    request: Request,
    condition: Annotated[Optional[str], Query()] = None,
    risk_level: Annotated[Optional[str], Query()] = None,
    source_type: Annotated[Optional[str], Query()] = None,
    defect_type: Annotated[Optional[str], Query()] = None,
    date_from: Annotated[Optional[str], Query()] = None,
    date_to: Annotated[Optional[str], Query()] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 500,
):
    """Returns longitudinal health trends, same-location deterioration analysis, and maintenance priorities."""
    parsed_from = _parse_date_filter(date_from, end_of_day=False)
    parsed_to = _parse_date_filter(date_to, end_of_day=True)
    if parsed_from is not None and parsed_to is not None and parsed_from > parsed_to:
        raise HTTPException(status_code=400, detail="date_from cannot be later than date_to.")

    base_url = resolve_base_url(request)
    try:
        session_factory = get_db_session_factory(request.app)
        return await run_in_threadpool(
            get_deterioration_analytics,
            session_factory,
            base_url=base_url,
            condition=condition,
            risk_level=risk_level,
            source_type=source_type,
            defect_type=defect_type,
            date_from=parsed_from,
            date_to=parsed_to,
            limit=limit,
        )
    except HTTPException:
        raise
    except SQLAlchemyError:
        logger.exception("Database error while computing deterioration analysis")
        raise HTTPException(status_code=503, detail="Database temporarily unavailable while computing deterioration analysis.")
    except Exception:
        logger.exception("Failed to compute deterioration analysis")
        raise HTTPException(status_code=500, detail="Failed to retrieve deterioration analysis.")


@app.get("/api/inspections/{inspection_id}")
async def get_inspection_detail(inspection_id: str, request: Request):
    """Returns full persisted details for a single inspection ID."""
    cleaned_id = inspection_id.strip()
    if not cleaned_id or len(cleaned_id) > 64:
        raise HTTPException(status_code=400, detail="Invalid inspection ID.")

    try:
        session_factory = get_db_session_factory(request.app)
        record = await run_in_threadpool(get_inspection_by_id, session_factory, cleaned_id)
    except SQLAlchemyError:
        logger.exception("Database error while fetching inspection %s", cleaned_id)
        raise HTTPException(status_code=503, detail="Database temporarily unavailable while loading inspection details.")
    except Exception:
        logger.exception("Failed to fetch inspection %s", cleaned_id)
        raise HTTPException(status_code=500, detail="Failed to retrieve inspection details.")

    if record is None:
        raise HTTPException(status_code=404, detail=f"Inspection '{cleaned_id}' not found.")

    base_url = resolve_base_url(request)
    return serialize_inspection_detail(record, base_url)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api:app", host=API_HOST, port=API_PORT, reload=API_RELOAD)

