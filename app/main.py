"""PCB inspection service with an optional category-specific baseline."""
import hashlib
import io
import json
import logging
import math
import os
import sqlite3
import time
import warnings
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal
from uuid import UUID, uuid4
from zipfile import BadZipFile

from fastapi import FastAPI, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from app.baseline import CATEGORIES, Baseline
from app.categorization import identify_and_score
from app.decision import LocalizedBaseline
from app.highres import HighResolutionExtractor, HighResolutionModel
from app.localization import localization_payload
from app.patchmodel import FeatureExtractor, PatchModel
from app.quality import assess_batch, summarize
from app.storage import InspectionStore, ReviewConflictError

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 16_000_000
STATIC = Path(__file__).parent / "static"
logger = logging.getLogger("uvicorn.error")
MODEL_DIRECTORY = Path(os.environ.get("PCB_MODEL_DIR", str(STATIC.parent.parent / "models/exp01")))
models: dict[str, Baseline] = {}
patch_models: dict[str, PatchModel] = {}
Category = Literal["pcb1", "pcb2", "pcb3", "pcb4"]
CategorySelection = Literal["auto", "pcb1", "pcb2", "pcb3", "pcb4"]
HumanDecision = Literal["accept", "reject", "needs_review"]
DefectType = Literal["unspecified", "scratch", "crack", "missing_component", "misplacement", "contamination", "other"]
Severity = Literal["unspecified", "minor", "major", "critical"]
store = InspectionStore(Path(os.environ.get("PCB_DB_PATH", str(STATIC.parent.parent / "data/runtime/inspections.sqlite3"))))


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    await run_in_threadpool(store.initialize)
    models.clear()
    for category in CATEGORIES:
        try:
            model = Baseline(MODEL_DIRECTORY, category)
            threshold = float(model.metadata["categories"][category]["threshold"])
            if not math.isfinite(threshold) or threshold < 0:
                raise ValueError("Invalid threshold.")
            with (MODEL_DIRECTORY / f"{category}.npz").open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            if digest != model.metadata["categories"][category]["artifact_sha256"]:
                raise ValueError("Reference bank checksum mismatch.")
            models[category] = model
        except (OSError, ValueError, KeyError, TypeError, EOFError, BadZipFile):
            logger.warning("Baseline unavailable for %s; image validation only.", category)
    logger.info("Loaded PCB baselines: %s", ", ".join(models) or "none")
    patch_models.clear()
    patch_directory = Path(os.environ.get("PCB_PATCH_MODEL_DIR") or str(STATIC.parent.parent / "models/exp02"))
    if os.environ.get("PCB_DETECTOR", "auto") != "baseline":
        try:
            metadata = json.loads((patch_directory / "model.json").read_text())
            if not metadata.get("complete"):
                raise ValueError("Patch model fitting is incomplete")
            for name, fingerprint in {"backbone.pt": metadata["backbone_sha256"], **{
                f"{category}.npz": metadata["categories"][category]["artifact_sha256"] for category in CATEGORIES}}.items():
                with (patch_directory / name).open("rb") as stream:
                    if hashlib.file_digest(stream, "sha256").hexdigest() != fingerprint:
                        raise ValueError("Patch artifact checksum mismatch")
            import torch
            torch.set_num_threads(4)
            extractor: FeatureExtractor
            if metadata.get("method") == "high_resolution_patch_distribution":
                if len(models) != len(CATEGORIES):
                    raise ValueError("High-resolution scoring requires all RGB reference banks")
                extractor = HighResolutionExtractor(patch_directory / "backbone.pt", "cpu")
                patch_models.update({c: HighResolutionModel(patch_directory, c, extractor, models[c]) for c in CATEGORIES})
            else:
                extractor = FeatureExtractor(patch_directory / "backbone.pt", "cpu")
                if os.environ.get("PCB_DETECTOR", "auto") != "exp02" and len(models) == len(CATEGORIES):
                    patch_models.update({c: LocalizedBaseline(patch_directory, c, extractor, models[c]) for c in CATEGORIES})
                else:
                    patch_models.update({c: PatchModel(patch_directory, c, extractor) for c in CATEGORIES})
        except (OSError, ValueError, KeyError, RuntimeError):
            logger.warning("Patch detector unavailable; using RGB baseline when available.")
    yield
    models.clear()
    patch_models.clear()


app = FastAPI(title="PCB Quality Inspection", version="1.1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


class Inspection(BaseModel):
    inspection_id: str
    created_at: str
    status: Literal["placeholder", "baseline", "patch_model"] = "placeholder"
    category: Category
    category_source: Literal["manual", "automatic"] = "manual"
    batch_id: str | None = None
    decision: Literal["manual_review"] = "manual_review"
    human_decision: HumanDecision | None = None
    review_comment: str | None = None
    reviewed_at: str | None = None
    review_revision: int = 0
    defect_type: DefectType = "unspecified"
    severity: Severity = "unspecified"
    defect_score: float | None = None
    threshold: float | None = None
    anomaly_detected: bool | None = None
    model_version: str | None = None
    localization: dict[str, Any] | None = None
    width: int
    height: int
    format: str
    elapsed_ms: float
    message: str = "Image validated. No model is available for this category; manual review is required."


class InspectionHistory(BaseModel):
    items: list[Inspection]
    total: int
    limit: int
    offset: int


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    human_decision: HumanDecision
    review_comment: Annotated[str, Field(max_length=1000)] = ""
    expected_revision: Annotated[int, Field(ge=0, strict=True)]
    defect_type: DefectType = "unspecified"
    severity: Severity = "unspecified"


class InspectionReview(BaseModel):
    inspection_id: str
    revision: int
    human_decision: HumanDecision
    review_comment: str
    reviewed_at: str
    defect_type: DefectType = "unspecified"
    severity: Severity = "unspecified"


class BatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: Annotated[str, Field(min_length=1, max_length=80)]


class ReviewHistory(BaseModel):
    items: list[InspectionReview]
    total: int
    limit: int
    offset: int


@app.middleware("http")
async def limit_request(request: Request, call_next):  # type: ignore[no-untyped-def]
    """Bound the full multipart body, including requests without Content-Length."""
    is_inspection = request.method == "POST" and request.url.path == "/api/inspect"
    is_review = (request.method == "POST" and (request.url.path == "/api/batches" or
                 (request.url.path.startswith("/api/inspections/") and request.url.path.endswith("/reviews"))))
    if is_inspection or is_review:
        maximum = MAX_UPLOAD_BYTES + 64 * 1024 if is_inspection else 16 * 1024
        size = 0
        chunks = []
        async for chunk in request.stream():
            size += len(chunk)
            if size > maximum:
                detail = "Request exceeds 5 MiB plus form overhead." if is_inspection else "Decision request exceeds 16 KiB."
                return JSONResponse(status_code=413, content={"detail": detail})
            chunks.append(chunk)
        request._body = b"".join(chunks)
    return await call_next(request)


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/api/health")
def health() -> dict[str, str | list[str]]:
    if not store.available():
        raise HTTPException(503, "Inspection storage is unavailable.")
    model_status = "ready" if len(models) == len(CATEGORIES) else "partial" if models else "not_loaded"
    return {"status": "ok", "model_status": model_status,
            "available_categories": sorted(models), "storage_status": "ready", "version": "1.1.0",
            "active_detector": "exp01" if patch_models and isinstance(next(iter(patch_models.values())), LocalizedBaseline)
            else str(next(iter(patch_models.values())).metadata["model_version"]).split("-")[0]
            if patch_models else "exp01" if models else "none",
            "localization_detector": str(next(iter(patch_models.values())).metadata["model_version"]).split("-")[0]
            if patch_models else "none"}


@app.post("/api/batches", status_code=201)
def create_batch(request: BatchRequest) -> dict[str, Any]:
    try:
        return store.create_batch(str(uuid4()), request.name, datetime.now(UTC).isoformat())
    except sqlite3.IntegrityError:
        raise HTTPException(409, "A simulated batch with this name already exists.") from None
    except sqlite3.Error:
        raise HTTPException(503, "Batch could not be saved.") from None


@app.get("/api/batches")
def batches() -> dict[str, Any]:
    try:
        return {"items": store.batches(), "is_simulated": True}
    except sqlite3.Error:
        raise HTTPException(503, "Batches are unavailable.") from None


@app.get("/api/quality")
def quality(
    batch_id: UUID | None = None, category: Category | None = None,
    minimum: Annotated[int, Query(ge=2, le=1000)] = 10,
    limit: Annotated[float, Query(gt=0, le=1)] = .2,
    increase: Annotated[float, Query(gt=0, le=1)] = .1,
) -> dict[str, Any]:
    try:
        all_batches, all_records = store.batches(), store.quality_records()
    except sqlite3.Error:
        raise HTTPException(503, "Quality statistics are unavailable.") from None
    if batch_id is not None and not any(batch["batch_id"] == str(batch_id) for batch in all_batches):
        raise HTTPException(404, "Batch not found.")
    selected = [row for row in all_records if (not batch_id or row["batch_id"] == str(batch_id))
                and (not category or row["category"] == category)]
    summaries = []
    for index, batch in enumerate(all_batches):
        current = [row for row in all_records if row["batch_id"] == batch["batch_id"] and (not category or row["category"] == category)]
        previous = [row for row in all_records if index + 1 < len(all_batches)
                    and row["batch_id"] == all_batches[index + 1]["batch_id"] and (not category or row["category"] == category)]
        summaries.append({**batch, **summarize(current), "alerts": assess_batch(current, previous, minimum, limit, increase)})
    return {"summary": summarize(selected), "by_category": {c: summarize([row for row in selected if row["category"] == c]) for c in CATEGORIES},
            "batches": [batch for batch in summaries if not batch_id or batch["batch_id"] == str(batch_id)],
            "alert_policy": {"minimum_per_category": minimum, "rate_limit": limit, "increase_percentage_points": increase * 100},
            "is_simulated": True, "notice": "Simulated batch sequence; not evidence of real production drift. Rates are per inspection, not necessarily unique physical pieces."}


@app.get("/api/inspections", response_model=InspectionHistory)
def history(
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    category: Category | None = None,
    batch_id: UUID | None = None,
) -> InspectionHistory:
    try:
        rows, total = store.list(limit, offset, category, str(batch_id) if batch_id else None)
    except sqlite3.Error:
        raise HTTPException(503, "Inspection history is unavailable. Try again later.") from None
    return InspectionHistory(items=[Inspection.model_validate(row) for row in rows],
                             total=total, limit=limit, offset=offset)


@app.get("/api/inspections/{inspection_id}", response_model=Inspection)
def inspection_detail(inspection_id: UUID) -> Inspection:
    try:
        row = store.get(str(inspection_id))
    except sqlite3.Error:
        raise HTTPException(503, "Inspection history is unavailable. Try again later.") from None
    if row is None:
        raise HTTPException(404, "Inspection not found.")
    return Inspection.model_validate(row)


@app.post("/api/inspections/{inspection_id}/reviews", response_model=Inspection)
def review_inspection(inspection_id: UUID, review: ReviewRequest) -> Inspection:
    try:
        row = store.review(str(inspection_id), review.human_decision, review.review_comment.strip(),
                           datetime.now(UTC).isoformat(), review.expected_revision, review.defect_type, review.severity)
    except ReviewConflictError:
        raise HTTPException(409, "This inspection has a newer decision. Reopen it from history before saving again.") from None
    except sqlite3.Error:
        logger.error("Review could not be saved: %s", inspection_id)
        raise HTTPException(503, "The human decision could not be saved. Try again later.") from None
    if row is None:
        raise HTTPException(404, "Inspection not found.")
    result = Inspection.model_validate(row)
    logger.info(json.dumps({"event": "human_review", "inspection_id": str(inspection_id),
                            "human_decision": result.human_decision, "revision": result.review_revision}))
    return result


@app.get("/api/inspections/{inspection_id}/reviews", response_model=ReviewHistory)
def review_history(
    inspection_id: UUID,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ReviewHistory:
    try:
        saved = store.reviews(str(inspection_id), limit, offset)
    except sqlite3.Error:
        raise HTTPException(503, "Decision history is unavailable. Try again later.") from None
    if saved is None:
        raise HTTPException(404, "Inspection not found.")
    rows, total = saved
    return ReviewHistory(items=[InspectionReview.model_validate(row) for row in rows],
                         total=total, limit=limit, offset=offset)


@app.post("/api/inspect", response_model=Inspection)
async def inspect_image(file: UploadFile, category: Annotated[CategorySelection, Form()] = "auto",
                        batch_id: Annotated[UUID | None, Form()] = None) -> Inspection:
    started = time.perf_counter()
    prediction = None
    try:
        data = await file.read(MAX_UPLOAD_BYTES + 1)
    finally:
        await file.close()
    if not data:
        raise HTTPException(400, "The image is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Image exceeds 5 MiB.")
    if batch_id is not None:
        try:
            known_batches = await run_in_threadpool(store.batches)
        except sqlite3.Error:
            raise HTTPException(503, "Batch could not be checked.") from None
        if not any(batch["batch_id"] == str(batch_id) for batch in known_batches):
            raise HTTPException(404, "Batch not found.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as image:
                width, height = image.size
                image_format = image.format
                if image_format not in {"PNG", "JPEG"}:
                    raise HTTPException(415, "Only JPEG and PNG images are supported.")
                if width * height > MAX_PIXELS:
                    raise HTTPException(413, "Image exceeds 16 million pixels.")
                image.verify()
            with Image.open(io.BytesIO(data)) as decoded:
                decoded.load()
                if category == "auto":
                    try:
                        prediction = await run_in_threadpool(identify_and_score, decoded, models)
                    except ValueError:
                        raise HTTPException(503, "Automatic category selection is unavailable. Choose a known PCB category manually.") from None
                    selected_category: Category = prediction["category"]
                else:
                    selected_category = category
                    if category in models:
                        prediction = await run_in_threadpool(models[category].predict, decoded)
                if selected_category in patch_models:
                    prediction = await run_in_threadpool(patch_models[selected_category].predict, decoded)
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise HTTPException(413, "Image dimensions exceed the safety limit.") from None
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError):
        raise HTTPException(415, "The file is not a readable JPEG or PNG image.") from None
    result = Inspection(
        inspection_id=str(uuid4()), width=width, height=height,
        created_at=datetime.now(UTC).isoformat(),
        category=selected_category,
        batch_id=str(batch_id) if batch_id else None,
        category_source="automatic" if category == "auto" else "manual",
        format=str(image_format), elapsed_ms=round((time.perf_counter() - started) * 1000, 2),
    )
    if prediction is not None:
        result.status = "patch_model" if "map" in prediction else "baseline"
        result.defect_score = prediction["anomaly_score"]
        result.threshold = prediction["threshold"]
        result.anomaly_detected = prediction["anomaly_detected"]
        result.model_version = prediction["model_version"]
        if "map" in prediction:
            result.localization = await run_in_threadpool(localization_payload, prediction)
        result.message = (
            "Experimental anomaly score, not a defect probability. Consult the frozen evaluation report "
            "for measured limitations. Manual review is required."
        )
        if category == "auto":
            result.message += (
                " Category estimated from the closest normal reference among PCB1–PCB4. "
                "Confirm the category; unsupported objects and unusual views may be misidentified."
            )
    try:
        await run_in_threadpool(store.save, result.model_dump())
    except sqlite3.Error:
        logger.error("Inspection could not be saved: %s", result.inspection_id)
        raise HTTPException(503, "Inspection could not be saved. No result was recorded; try again later.") from None
    logger.info(json.dumps({"event": "inspection", "inspection_id": result.inspection_id,
                            "status": result.status, "decision": result.decision,
                            "category": result.category, "category_source": result.category_source,
                            "model_version": result.model_version,
                            "elapsed_ms": result.elapsed_ms}))
    return result
