import logging
import time
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from app.audit_log import write_auth_audit
from app.config import settings
from app.database import get_db_session
from app.models_db import Attendance, Student
from app.schemas import AttendanceFaceResponse, AuthenticateRequest, FacePositionResponse, MassAttendanceResponse
from app.utils.image_utils import decode_base64_image, InvalidImageError
from app.vector_store import get_vector_store

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])
logger = logging.getLogger(__name__)


@router.post("/position", response_model=FacePositionResponse)
async def assess_position(payload: AuthenticateRequest, request: Request):
    """Detection-only positioning endpoint retained for the enrollment flow."""
    try:
        image_bgr = decode_base64_image(payload.image_base64)
    except InvalidImageError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    assessment = await run_in_threadpool(
        request.app.state.pipeline.assess_position, image_bgr, payload.pose or "center"
    )
    return FacePositionResponse(**assessment.__dict__)


def _best_match(vector_store, embeddings):
    """Use the established FAISS/cosine search for all configured variants."""
    scores: dict[str, float] = {}
    for embedding in embeddings.values():
        for student_id, score in vector_store.search(embedding, top_k=3):
            scores[student_id] = max(scores.get(student_id, -1.0), score)
    return max(scores.items(), key=lambda item: item[1]) if scores else (None, None)


@router.post("/authenticate", response_model=MassAttendanceResponse)
async def authenticate(
    payload: AuthenticateRequest,
    request: Request,
    db: AsyncSession = Depends(get_db_session),
):
    """Recognize every face in a camera frame and mark matches present once/day."""
    started = time.perf_counter()
    try:
        image_bgr = decode_base64_image(payload.image_base64)
    except InvalidImageError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

    processed_faces, timings, models = await run_in_threadpool(
        request.app.state.pipeline.process_for_attendance, image_bgr
    )
    vector_store = get_vector_store(models["recognition"])
    search_started = time.perf_counter()
    candidates = []
    for item in processed_faces:
        student_id, similarity = _best_match(vector_store, item.embeddings) if item.embeddings else (None, None)
        candidates.append((item, student_id, similarity))
    timings["faiss_search"] = round((time.perf_counter() - search_started) * 1000, 2)
    request.app.state.metrics["faiss_latencies"].append(timings["faiss_search"])

    matched_ids = {
        student_id for _item, student_id, similarity in candidates
        if student_id is not None and similarity is not None and similarity >= settings.COSINE_SIMILARITY_THRESHOLD
    }
    students = {}
    if matched_ids:
        rows = await db.execute(select(Student).where(Student.student_id.in_(matched_ids)))
        students = {student.student_id: student for student in rows.scalars()}

    attendance_date = datetime.now().date()
    existing_attendance: set[str] = set()
    if students:
        rows = await db.execute(
            select(Attendance.student_id).where(
                Attendance.student_id.in_(students.keys()), Attendance.attendance_date == attendance_date
            )
        )
        existing_attendance = set(rows.scalars())

    faces: list[AttendanceFaceResponse] = []
    marked_this_frame: set[str] = set()
    for item, student_id, similarity in candidates:
        bbox = [round(float(value), 2) for value in item.face.bbox]
        recognized = (
            item.reason is None and student_id is not None and similarity is not None
            and similarity >= settings.COSINE_SIMILARITY_THRESHOLD and student_id in students
        )
        attendance_recorded = False
        if recognized and student_id not in existing_attendance and student_id not in marked_this_frame:
            db.add(Attendance(student_id=student_id, attendance_date=attendance_date))
            marked_this_frame.add(student_id)
            attendance_recorded = True

        if recognized:
            reason, message, name = "authenticated", "Recognized", students[student_id].name
        elif item.reason:
            reason, message, name = item.reason, "Unknown", None
        elif student_id is None:
            reason, message, name = "no_matching_enrollment", "Unknown", None
        elif student_id not in students:
            reason, message, name = "matched_student_record_missing", "Unknown", None
        else:
            reason, message, name = "similarity_below_threshold", "Unknown", None

        faces.append(AttendanceFaceResponse(
            bbox=bbox, recognized=recognized, student_id=student_id if recognized else None,
            name=name, similarity_score=round(similarity, 4) if similarity is not None else None,
            liveness_score=item.liveness_score, face_visibility_score=item.visibility_score,
            reason=reason, message=message, attendance_recorded=attendance_recorded,
        ))
        write_auth_audit(
            authenticated=recognized, student_id=student_id if recognized else None, reason=reason,
            similarity_score=similarity, liveness_score=item.liveness_score, timings=timings,
            total_ms=(time.perf_counter() - started) * 1000,
        )

    if marked_this_frame:
        try:
            await db.commit()
        except IntegrityError:
            # Another worker may have marked the same student between our
            # lookup and insert. The DB constraint is the final safeguard.
            await db.rollback()
            for face in faces:
                if face.student_id in marked_this_frame:
                    face.attendance_recorded = False
    request.app.state.model_manager.metrics.record_pipeline_inference(timings)
    timings["total"] = round(sum(timings.values()), 2)
    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
    logger.info("mass_attendance_result", extra={"event": "mass_attendance_result", "face_count": len(faces), "recognized_count": sum(face.recognized for face in faces), "latency_ms": elapsed_ms})
    return MassAttendanceResponse(
        faces=faces, models=models, latency_ms=elapsed_ms, step_latencies_ms=timings,
        message=(f"Processed {len(faces)} face(s)" if faces else "No faces detected"),
    )
