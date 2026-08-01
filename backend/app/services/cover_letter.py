"""Cover letter generation from analysis resume + job description."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import AnalysisRun, CoverLetter, JobDescription, Resume, ResumeVersion
from app.services.analysis import get_analysis
from app.services.llm import get_llm_client, safe_complete_json

COVER_LETTER_PROMPT_VERSION = "cover_letter_v1"

COVER_LETTER_SYSTEM = """You write concise, tailored cover letters for software/engineering roles.
Return JSON only: {"cover_letter": "..."}.
Rules:
- 3 short paragraphs max
- No protected attributes (age, gender, race, nationality, religion, disability, photo, marital status)
- Do not invent employers or degrees not present in the resume
- Mirror the job's key skills naturally
- Professional tone unless asked otherwise
"""


def create_cover_letter_row(
    db: Session,
    *,
    user_id: UUID,
    analysis_id: UUID,
    tone: str = "professional",
    settings: Settings | None = None,
) -> CoverLetter:
    settings = settings or get_settings()
    run = get_analysis(db, analysis_id, user_id)
    client = get_llm_client(settings)
    row = CoverLetter(
        user_id=user_id,
        analysis_run_id=run.id,
        status="queued",
        tone=tone or "professional",
        prompt_version=COVER_LETTER_PROMPT_VERSION,
        model_name=getattr(client, "model_name", settings.llm_provider),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


async def execute_cover_letter_job(cover_letter_id: UUID, user_id: UUID) -> None:
    # Import at call time so tests (and rebinds) always hit the current engine.
    from app.db.session import SessionLocal

    settings = get_settings()
    db = SessionLocal()
    try:
        row = (
            db.query(CoverLetter)
            .filter(CoverLetter.id == cover_letter_id, CoverLetter.user_id == user_id)
            .one_or_none()
        )
        if not row:
            return

        row.status = "generating"
        row.updated_at = datetime.now(timezone.utc)
        db.commit()

        run = db.get(AnalysisRun, row.analysis_run_id)
        if not run:
            row.status = "failed"
            row.error_message = "Analysis not found"
            db.commit()
            return

        resume = db.get(Resume, run.resume_id)
        jd = db.get(JobDescription, run.job_description_id) if run.job_description_id else None
        version = (
            db.query(ResumeVersion)
            .filter(ResumeVersion.analysis_run_id == run.id)
            .order_by(ResumeVersion.version_number.desc())
            .first()
        )
        structured = (version.structured_data if version else None) or (
            resume.structured_data if resume else {}
        )

        client = get_llm_client(settings)
        try:
            payload = await safe_complete_json(
                client,
                COVER_LETTER_SYSTEM,
                (
                    f"Tone: {row.tone}\n"
                    f"Target role: {run.target_role or 'the role'}\n"
                    f"Experience level: {run.experience_level or 'n/a'}\n\n"
                    f"Structured resume JSON:\n{structured}\n\n"
                    f"Job description:\n{(jd.raw_text[:8000] if jd else 'No job description provided.')}\n\n"
                    f"Resume excerpt:\n{(resume.extracted_text or '')[:4000]}\n"
                ),
            )
            body = str(payload.get("cover_letter") or payload.get("rewritten_text") or "").strip()
            if not body:
                raise ValueError("Cover letter generation returned empty text")
            row.body = body
            row.status = "completed"
            row.error_message = None
            row.updated_at = datetime.now(timezone.utc)
            db.commit()
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            row = db.get(CoverLetter, cover_letter_id)
            if row:
                row.status = "failed"
                row.error_message = str(exc)
                row.updated_at = datetime.now(timezone.utc)
                db.commit()
    finally:
        db.close()


def get_cover_letter(db: Session, cover_letter_id: UUID, user_id: UUID) -> CoverLetter:
    row = (
        db.query(CoverLetter)
        .filter(CoverLetter.id == cover_letter_id, CoverLetter.user_id == user_id)
        .one_or_none()
    )
    if not row:
        raise ValueError("Cover letter not found")
    return row


def list_cover_letters(db: Session, analysis_id: UUID, user_id: UUID) -> list[CoverLetter]:
    get_analysis(db, analysis_id, user_id)
    return (
        db.query(CoverLetter)
        .filter(CoverLetter.analysis_run_id == analysis_id, CoverLetter.user_id == user_id)
        .order_by(CoverLetter.created_at.desc())
        .all()
    )


def update_cover_letter(
    db: Session,
    *,
    user_id: UUID,
    cover_letter_id: UUID,
    body: str,
) -> CoverLetter:
    row = get_cover_letter(db, cover_letter_id, user_id)
    if row.status not in {"completed", "failed"}:
        raise ValueError("Cover letter is still generating")
    text = body.strip()
    if len(text) < 40:
        raise ValueError("Cover letter body is too short")
    row.body = text
    row.status = "completed"
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return row
