import os
import shutil
import threading
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, File, UploadFile, HTTPException, Form, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

# Import existing pipeline function and detector from main.py
from main import run_pipeline, DEFAULT_MODEL
from algorithms.track_detector import TrackDetector

ROOT = Path(__file__).resolve().parent
DATASETS_DIR = ROOT / "datasets" / "railway_dataset" / "test" / "images"
OUTPUTS_DIR = ROOT / "outputs"
UPLOADS_DIR = OUTPUTS_DIR / "live_uploads"
LIVE_INSPECT_DIR = OUTPUTS_DIR / "live_inspection"

# Ensure directories exist
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
LIVE_INSPECT_DIR.mkdir(parents=True, exist_ok=True)

_detector_init_lock = threading.Lock()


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


@asynccontextmanager
async def lifespan(app_instance: FastAPI):
    """Preloads YOLO model weights once at FastAPI startup."""
    get_cached_detector(app_instance)
    yield
    app_instance.state.detector = None


app = FastAPI(
    title="Autonomous Railway Track Health Intelligence API",
    description="Backend API running self-validating computer vision inspection pipeline",
    version="1.0.0",
    lifespan=lifespan,
)

# Enable CORS for React Vite frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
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
def get_test_images():
    """Returns list of available test images from dataset directory."""
    if not DATASETS_DIR.exists():
        return {"images": []}
    
    image_files = sorted([
        f.name for f in DATASETS_DIR.iterdir()
        if f.is_file() and f.suffix.lower() in {".jpg", ".jpeg", ".png"}
    ])
    
    base_url = "http://127.0.0.1:8000"
    
    items = []
    for img_name in image_files:
        items.append({
            "id": img_name,
            "filename": img_name,
            "url": f"{base_url}/datasets/railway_dataset/test/images/{img_name}",
            "shortName": img_name.split('.')[0][:20]
        })
        
    return {"images": items}


@app.post("/api/inspect")
@app.post("/predict")
async def inspect_image(
    request: Request,
    file: Optional[UploadFile] = File(None),
    test_image: Optional[str] = Form(None)
):
    """
    Receives an uploaded image or test_image filename from datasets,
    runs the self-calibration, YOLO defect detection, reliability evaluation,
    and decision support pipeline, returning real inspection results.
    """
    upload_file_path = None
    original_filename = "test_image.jpg"

    if file is not None and file.filename:
        # Validate file extension
        allowed_extensions = {".jpg", ".jpeg", ".png"}
        file_ext = Path(file.filename).suffix.lower()
        if file_ext not in allowed_extensions:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid file type '{file_ext}'. Allowed formats: JPG, JPEG, PNG."
            )

        original_filename = file.filename
        safe_filename = f"upload_{int(time.time())}_{uuid.uuid4().hex[:6]}_{file.filename}"
        upload_file_path = UPLOADS_DIR / safe_filename

        try:
            with open(upload_file_path, "wb") as buffer:
                shutil.copyfileobj(file.file, buffer)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Failed to save upload: {str(e)}")

    elif test_image:
        target_path = DATASETS_DIR / test_image
        if not target_path.exists():
            raise HTTPException(status_code=404, detail=f"Test image '{test_image}' not found in dataset.")
        
        original_filename = test_image
        safe_filename = f"dataset_{int(time.time())}_{test_image}"
        upload_file_path = UPLOADS_DIR / safe_filename
        shutil.copy(target_path, upload_file_path)
    else:
        raise HTTPException(
            status_code=400,
            detail="No image provided. Upload a file or specify a valid test_image."
        )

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
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Inspection pipeline failure: {str(e)}"
        )

    # Parse metrics
    q_before = float(report["image_quality"]["before"])
    q_after = float(report["image_quality"]["after"])
    q_gain = round(q_after - q_before, 2)
    
    stability = float(report["calibration"]["stability_score"])
    detections = report.get("detections", [])
    defect_count = len(detections)
    defect_type = detections[0]["class_name"] if defect_count > 0 else "None"
    confidence = float(detections[0]["confidence"]) if defect_count > 0 else 0.0

    reliability = float(report["inspection_reliability"]["reliability_score"])
    reliability_status = report["inspection_reliability"]["reliability_status"]
    is_trustworthy = bool(report["inspection_reliability"]["is_trustworthy"])

    health = report["health_assessment"]
    decision = report["decision_support"]

    calib_ops = report["calibration"].get("operations", [])
    calibration_applied = report["calibration"].get("improved", False) and len(calib_ops) > 0 and not any("None" in op or "Reverted" in op for op in calib_ops)
    calib_method = ", ".join(calib_ops) if calibration_applied else "Calibration not required (Quality optimal)"

    base_url = "http://127.0.0.1:8000"

    # Format bounding boxes list
    formatted_defects = []
    for d in detections:
        bbox = d.get("bbox_xyxy", [0, 0, 0, 0])
        formatted_defects.append({
            "class": d.get("class_name", "defect"),
            "confidence": float(d.get("confidence", 0.0)),
            "bounding_box": {
                "x1": round(bbox[0], 1),
                "y1": round(bbox[1], 1),
                "x2": round(bbox[2], 1),
                "y2": round(bbox[3], 1)
            }
        })

    original_url = f"{base_url}/outputs/live_uploads/{upload_file_path.name}"
    calibrated_url = f"{base_url}/outputs/live_inspection/{run_id}/calibrated_image.jpg"
    annotated_url = f"{base_url}/outputs/live_inspection/{run_id}/final_inspection_result.jpg"

    response_payload = {
        "success": True,
        "id": run_id,
        "filename": original_filename,
        "image": original_filename,
        "shortName": original_filename.split('.')[0][:20],
        
        "original_image": original_url,
        "calibrated_image": calibrated_url,
        "annotated_image": annotated_url,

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
        "image_urls": {
            "original": original_url,
            "calibrated": calibrated_url,
            "annotated": annotated_url
        }
    }

    return response_payload


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api:app", host="127.0.0.1", port=8000, reload=True)

