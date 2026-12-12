"""
Bridge between Django and the AI inference module (ai/agritech_ai).

Contract with the AI module (see docs/API_CONTRACT.md, section "AI integration"):

    grader.predict_bytes(image_bytes: bytes) -> {
        "predicted_class": "Tomato___Early_blight",
        "grade": "A" | "B" | "DISCARD",
        "confidence": 0.0 .. 1.0,
        "model_version": "mobilenetv2-plantvillage-...",
    }

Nothing in here may ever lose a batch or a photo: every failure is caught and
stored as a FAILED GradingResult, and the batch stays in the database.
"""
import logging
from pathlib import Path
import sys
import threading

from django.conf import settings
from django.db import transaction

from audit.services import record_event

from .models import CropBatch, CropPhoto, Grade, GradingResult

logger = logging.getLogger(__name__)

_grader = None
_grader_key = None
_grader_lock = threading.Lock()

# Worst grade wins when a batch has several photos.
_SEVERITY = {Grade.A: 0, Grade.B: 1, Grade.DISCARD: 2}


class GraderUnavailable(Exception):
    pass


def get_grader():
    """Return the loaded model wrapper, or None when AI grading is disabled."""
    global _grader, _grader_key
    backend = getattr(settings, "AI_GRADER_BACKEND", "torch")
    if backend == "disabled":
        return None
    if backend != "torch":
        raise GraderUnavailable(f"Unknown AI_GRADER_BACKEND '{backend}'.")

    arch = getattr(settings, "AI_MODEL_ARCH", "resnet50").lower()
    if arch in ("efficientnet", "legacy", "produce_grader"):
        resolved_arch = "efficientnet"
        model_path = getattr(settings, "AI_MODEL_PATH", None)
    else:
        resolved_arch = "resnet50"
        model_path = getattr(settings, "AI_RESNET50_MODEL_PATH", None)

    key = (backend, resolved_arch, str(model_path))
    with _grader_lock:
        if _grader is None or _grader_key != key:
            ai_module_path = str(settings.AI_MODULE_PATH)
            pkg_dir = str(Path(ai_module_path) / "agritech_ai")
            for p in (ai_module_path, pkg_dir):
                if p not in sys.path:
                    sys.path.insert(0, p)
            try:
                if resolved_arch == "efficientnet":
                    from grade_predictor import ProduceGrader

                    _grader = ProduceGrader(model_path=model_path) if model_path else ProduceGrader()
                else:
                    from resnet50_predictor import ResNet50FreshnessPredictor

                    _grader = (
                        ResNet50FreshnessPredictor(model_path=model_path)
                        if model_path
                        else ResNet50FreshnessPredictor()
                    )
                _grader_key = key
            except Exception as exc:
                raise GraderUnavailable(f"AI model could not be loaded: {exc}") from exc
    return _grader


def _validated(output) -> dict:
    """Never trust another module blindly: check the shape of its answer."""
    if not isinstance(output, dict):
        raise ValueError("AI module returned a non-dict result.")
    grade = output.get("grade")
    confidence = output.get("confidence")
    if grade not in Grade.values:
        raise ValueError(f"AI module returned an unknown grade: {grade!r}")
    if not isinstance(confidence, (int, float)) or not 0.0 <= float(confidence) <= 1.0:
        raise ValueError(f"AI module returned an invalid confidence: {confidence!r}")
    return {
        "predicted_class": str(output.get("predicted_class", ""))[:100],
        "grade": grade,
        "confidence": float(confidence),
        "model_version": str(output.get("model_version", ""))[:64],
    }


def grade_photo(photo: CropPhoto):
    """Run the model on one photo and store the outcome. Returns the
    GradingResult, or None when AI grading is disabled."""
    try:
        grader = get_grader()
        if grader is None:
            return None
        with photo.image.open("rb") as handle:
            image_bytes = handle.read()
        fields = _validated(grader.predict_bytes(image_bytes))
        result = GradingResult.objects.create(
            batch=photo.batch, photo=photo, source=GradingResult.Source.MODEL,
            status=GradingResult.Status.SUCCESS, **fields,
        )
    except Exception as exc:  # deliberately broad: grading must never break an upload
        logger.warning("Grading failed for photo %s: %s", photo.id, exc)
        result = GradingResult.objects.create(
            batch=photo.batch, photo=photo, source=GradingResult.Source.MODEL,
            status=GradingResult.Status.FAILED, error_message=str(exc)[:255],
        )
    recompute_batch_grade(photo.batch)
    return result


def grade_pending_photos(batch: CropBatch) -> int:
    """(Re)try every photo that has no successful model result yet."""
    attempted = 0
    for photo in batch.photos.all():
        already_done = photo.gradings.filter(
            source=GradingResult.Source.MODEL, status=GradingResult.Status.SUCCESS
        ).exists()
        if not already_done and grade_photo(photo) is not None:
            attempted += 1
    return attempted


@transaction.atomic
def set_manual_grade(batch: CropBatch, grade: str, note: str, actor) -> GradingResult:
    result = GradingResult.objects.create(
        batch=batch, source=GradingResult.Source.MANUAL, status=GradingResult.Status.SUCCESS,
        grade=grade, model_version="manual", error_message=note[:255], graded_by=actor,
    )
    recompute_batch_grade(batch, actor=actor)
    return result


@transaction.atomic
def recompute_batch_grade(batch: CropBatch, actor=None) -> CropBatch:
    """Derive the batch grade from its grading history.

    1. A manual grade by an administrator overrides the model (latest wins).
    2. Otherwise the WORST grade among the successfully graded photos wins,
       with the lowest confidence among the photos that produced it.
    """
    batch = CropBatch.objects.select_for_update().get(pk=batch.pk)
    old = (batch.grade, batch.grade_confidence, batch.grading_status)
    results = list(batch.gradings.all())

    manual = next((r for r in results if r.source == GradingResult.Source.MANUAL), None)  # newest first
    successes = [
        r for r in results
        if r.source == GradingResult.Source.MODEL and r.status == GradingResult.Status.SUCCESS
    ]
    if manual:
        batch.grade, batch.grade_confidence = manual.grade, None
        batch.grading_status = CropBatch.GradingStatus.GRADED
    elif successes:
        # Only the newest successful result per photo counts.
        latest_per_photo = {}
        for r in successes:
            latest_per_photo.setdefault(r.photo_id, r)
        worst = max(_SEVERITY[r.grade] for r in latest_per_photo.values())
        deciding = [r for r in latest_per_photo.values() if _SEVERITY[r.grade] == worst]
        batch.grade = deciding[0].grade
        batch.grade_confidence = min(r.confidence for r in deciding)
        batch.grading_status = CropBatch.GradingStatus.GRADED
    else:
        batch.grade, batch.grade_confidence = None, None
        batch.grading_status = (
            CropBatch.GradingStatus.FAILED if results else CropBatch.GradingStatus.PENDING
        )

    if old != (batch.grade, batch.grade_confidence, batch.grading_status):
        batch.save(update_fields=["grade", "grade_confidence", "grading_status", "updated_at"])
        if batch.grading_status == CropBatch.GradingStatus.GRADED:
            source = "manual" if manual else "model"
            record_event(
                "batch.graded", "batch", batch.id,
                {"grade": batch.grade, "confidence": batch.grade_confidence, "source": source}, actor=actor,
            )
            if settings.AUTO_PUBLISH_ELIGIBLE_BATCHES and not batch.is_listed:
                from marketplace.services import eligibility_problem, publish_batch

                if eligibility_problem(batch) is None:
                    publish_batch(batch, actor=actor)
    return batch