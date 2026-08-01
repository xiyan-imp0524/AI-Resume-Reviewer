from uuid import UUID
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import resolve_user
from app.db.session import get_db
from app.models import User
from app.schemas import CoverLetterCreate, CoverLetterResponse, CoverLetterUpdate
from app.services import cover_letter as cover_letter_service
from app.services import export_docs
from app.services.analysis import get_analysis

router = APIRouter(tags=["cover-letters"])


def _file_response(content: bytes, media_type: str, filename: str) -> Response:
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

def _to_response(row) -> CoverLetterResponse:
    return CoverLetterResponse(
        id=row.id,
        analysis_run_id=row.analysis_run_id,
        status=row.status,
        tone=row.tone,
        body=row.body,
        prompt_version=row.prompt_version,
        model_name=row.model_name,
        error_message=row.error_message,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@router.post("/cover-letters", response_model=CoverLetterResponse)
async def create_cover_letter(
    payload: CoverLetterCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(resolve_user),
) -> CoverLetterResponse:
    try:
        row = cover_letter_service.create_cover_letter_row(
            db,
            user_id=user.id,
            analysis_id=payload.analysis_id,
            tone=payload.tone,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    background_tasks.add_task(cover_letter_service.execute_cover_letter_job, row.id, user.id)
    return _to_response(row)


@router.get("/analyses/{analysis_id}/cover-letters", response_model=list[CoverLetterResponse])
async def list_cover_letters(
    analysis_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(resolve_user),
) -> list[CoverLetterResponse]:
    try:
        rows = cover_letter_service.list_cover_letters(db, analysis_id, user.id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return [_to_response(r) for r in rows]


@router.get("/cover-letters/{cover_letter_id}", response_model=CoverLetterResponse)
async def get_cover_letter(
    cover_letter_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(resolve_user),
) -> CoverLetterResponse:
    try:
        row = cover_letter_service.get_cover_letter(db, cover_letter_id, user.id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _to_response(row)


@router.put("/cover-letters/{cover_letter_id}", response_model=CoverLetterResponse)
async def update_cover_letter(
    cover_letter_id: UUID,
    payload: CoverLetterUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(resolve_user),
) -> CoverLetterResponse:
    try:
        row = cover_letter_service.update_cover_letter(
            db,
            user_id=user.id,
            cover_letter_id=cover_letter_id,
            body=payload.body,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _to_response(row)


@router.get("/cover-letters/{cover_letter_id}/export")
async def export_cover_letter(
    cover_letter_id: UUID,
    format: Literal["pdf", "docx"] = Query("pdf"),
    db: Session = Depends(get_db),
    user: User = Depends(resolve_user),
):
    try:
        row = cover_letter_service.get_cover_letter(db, cover_letter_id, user.id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if row.status not in {"completed", "failed"} or not (row.body or "").strip():
        raise HTTPException(status_code=400, detail="Cover letter is not ready to export")
    role = None
    try:
        run = get_analysis(db, row.analysis_run_id, user.id)
        role = run.target_role
    except ValueError:
        role = None
    content, media, ext = export_docs.export_cover_letter(row, format, role=role)
    return _file_response(content, media, f"cover-letter-{cover_letter_id}.{ext}")
