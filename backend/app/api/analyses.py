from uuid import UUID
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import resolve_user
from app.core.config import get_settings
from app.db.session import get_db
from app.models import User
from app.schemas import (
    AnalysisCreate,
    AnalysisResponse,
    AnalysisSummary,
    CategoryScores,
    ExportResponse,
    ImprovedResumeResponse,
    JobStatusResponse,
    RecommendationOut,
    RewriteCreate,
    RewriteResponse,
    RewriteSectionOut,
    RewriteWorkspaceResponse,
)
from app.services import analysis as analysis_service
from app.services import export_docs
from app.services import rewrite_workspace
from app.services.queue import enqueue_analysis_job

router = APIRouter(tags=["analyses"])


def _file_response(content: bytes, media_type: str, filename: str) -> Response:
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

def _to_response(run, job_id: UUID | None = None) -> AnalysisResponse:
    settings = get_settings()
    scores = None
    if run.scores:
        s = run.scores
        scores = CategoryScores(
            content_quality=s.content_quality,
            job_relevance=s.job_relevance,
            achievements=s.achievements,
            skills_match=s.skills_match,
            readability=s.readability,
            ats_compatibility=s.ats_compatibility,
            overall_score=s.overall_score,
            job_match_score=s.job_match_score,
            ats_score=s.ats_score,
            skill_match_pct=s.skill_match_pct,
            experience_match_pct=s.experience_match_pct,
            keyword_match_pct=s.keyword_match_pct,
            responsibility_match_pct=s.responsibility_match_pct,
        )
    return AnalysisResponse(
        id=run.id,
        status=run.status,
        resume_id=run.resume_id,
        job_description_id=run.job_description_id,
        target_role=run.target_role,
        experience_level=run.experience_level,
        model_name=run.model_name,
        prompt_version=run.prompt_version,
        progress_message=getattr(run, "progress_message", None),
        progress_pct=getattr(run, "progress_pct", 0) or 0,
        job_id=job_id,
        scores=scores,
        strengths=list(run.strengths or []),
        weaknesses=list(run.weaknesses or []),
        missing_keywords=list(run.missing_keywords or []),
        matched_skills=list(run.matched_skills or []),
        recommendations=[
            RecommendationOut(
                id=r.id,
                priority=r.priority,  # type: ignore[arg-type]
                section=r.section,
                message=r.message,
            )
            for r in (run.recommendations or [])
        ],
        error_message=run.error_message,
        disclaimer=settings.disclaimer,
        created_at=run.created_at,
        completed_at=run.completed_at,
    )


@router.post("/analyses", response_model=AnalysisResponse)
async def create_analysis(
    payload: AnalysisCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    user: User = Depends(resolve_user),
) -> AnalysisResponse:
    try:
        run, job = analysis_service.create_analysis_run(
            db,
            user_id=user.id,
            resume_id=payload.resume_id,
            job_description_id=payload.job_description_id,
            target_role=payload.target_role,
            experience_level=payload.experience_level,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    queue_job_id = await enqueue_analysis_job(
        analysis_id=run.id,
        user_id=user.id,
        job_id=job.id,
    )
    if queue_job_id:
        job.queue_job_id = queue_job_id
        db.add(job)
        db.commit()
    else:
        # inline / Redis unavailable — run in-process after response
        background_tasks.add_task(
            analysis_service.execute_analysis_job,
            run.id,
            user.id,
            job.id,
        )

    return _to_response(run, job_id=job.id)


@router.get("/jobs/{job_id}", response_model=JobStatusResponse)
async def get_job_status(
    job_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(resolve_user),
) -> JobStatusResponse:
    try:
        job = analysis_service.get_job(db, job_id, user.id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return JobStatusResponse(
        id=job.id,
        job_type=job.job_type,
        status=job.status,
        progress_message=job.progress_message,
        progress_pct=job.progress_pct,
        analysis_run_id=job.analysis_run_id,
        error_message=job.error_message,
        created_at=job.created_at,
        started_at=job.started_at,
        completed_at=job.completed_at,
    )


@router.get("/analyses", response_model=list[AnalysisSummary])
async def list_analyses(
    db: Session = Depends(get_db),
    user: User = Depends(resolve_user),
) -> list[AnalysisSummary]:
    runs = analysis_service.list_analyses(db, user.id)
    return [
        AnalysisSummary(
            id=r.id,
            status=r.status,
            target_role=r.target_role,
            overall_score=r.scores.overall_score if r.scores else None,
            job_match_score=r.scores.job_match_score if r.scores else None,
            ats_score=r.scores.ats_score if r.scores else None,
            created_at=r.created_at,
        )
        for r in runs
    ]


@router.get("/analyses/{analysis_id}", response_model=AnalysisResponse)
async def get_analysis(
    analysis_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(resolve_user),
) -> AnalysisResponse:
    try:
        run = analysis_service.get_analysis(db, analysis_id, user.id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _to_response(run)


@router.get("/analyses/{analysis_id}/export")
async def export_analysis(
    analysis_id: UUID,
    format: Literal["md", "pdf", "docx"] = Query("md"),
    db: Session = Depends(get_db),
    user: User = Depends(resolve_user),
):
    settings = get_settings()
    try:
        run = analysis_service.get_analysis(db, analysis_id, user.id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if format == "md":
        md = analysis_service.build_markdown_report(run, settings.disclaimer)
        return ExportResponse(analysis_id=run.id, markdown=md, disclaimer=settings.disclaimer)

    content, media, ext = export_docs.export_analysis_report(run, settings.disclaimer, format)
    return _file_response(content, media, f"resume-signal-report-{analysis_id}.{ext}")


@router.get("/analyses/{analysis_id}/improved-resume/export")
async def export_improved_resume(
    analysis_id: UUID,
    format: Literal["pdf", "docx"] = Query("pdf"),
    db: Session = Depends(get_db),
    user: User = Depends(resolve_user),
):
    try:
        version = rewrite_workspace.get_improved_resume(db, analysis_id, user.id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    content, media, ext = export_docs.export_improved_resume(version.structured_data, format)
    return _file_response(content, media, f"improved-resume-{analysis_id}.{ext}")


def _rewrite_out(row) -> RewriteResponse:
    return RewriteResponse(
        id=row.id,
        analysis_run_id=row.analysis_run_id,
        section_type=row.section_type,
        section_key=getattr(row, "section_key", None),
        label=getattr(row, "label", None),
        status=getattr(row, "status", "proposed") or "proposed",
        original_text=row.original_text,
        rewritten_text=row.rewritten_text,
        instruction=row.instruction,
        created_at=row.created_at,
        decided_at=getattr(row, "decided_at", None),
    )


@router.get("/analyses/{analysis_id}/rewrite-workspace", response_model=RewriteWorkspaceResponse)
async def get_rewrite_workspace(
    analysis_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(resolve_user),
) -> RewriteWorkspaceResponse:
    try:
        data = rewrite_workspace.list_workspace_sections(db, analysis_id, user.id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return RewriteWorkspaceResponse(
        analysis_id=data["analysis_id"],
        version_id=data["version_id"],
        version_number=data["version_number"],
        sections=[RewriteSectionOut(**s) for s in data["sections"]],
        proposals=[_rewrite_out(p) for p in data["proposals"]],
        structured_data=data["structured_data"],
    )


@router.get("/analyses/{analysis_id}/improved-resume", response_model=ImprovedResumeResponse)
async def get_improved_resume(
    analysis_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(resolve_user),
) -> ImprovedResumeResponse:
    try:
        version = rewrite_workspace.get_improved_resume(db, analysis_id, user.id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return ImprovedResumeResponse(
        version_id=version.id,
        analysis_id=analysis_id,
        version_number=version.version_number,
        label=version.label,
        structured_data=version.structured_data,
        updated_at=version.updated_at,
    )


@router.post("/rewrites", response_model=RewriteResponse)
async def create_rewrite(
    payload: RewriteCreate,
    db: Session = Depends(get_db),
    user: User = Depends(resolve_user),
) -> RewriteResponse:
    try:
        row = await rewrite_workspace.propose_rewrite(
            db,
            user_id=user.id,
            analysis_id=payload.analysis_id,
            section_type=payload.section_type,
            original_text=payload.original_text,
            instruction=payload.instruction,
            section_key=payload.section_key,
            label=payload.label,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _rewrite_out(row)


@router.post("/rewrites/{rewrite_id}/accept", response_model=RewriteResponse)
async def accept_rewrite(
    rewrite_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(resolve_user),
) -> RewriteResponse:
    try:
        row = rewrite_workspace.accept_rewrite(db, user_id=user.id, rewrite_id=rewrite_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _rewrite_out(row)


@router.post("/rewrites/{rewrite_id}/reject", response_model=RewriteResponse)
async def reject_rewrite(
    rewrite_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(resolve_user),
) -> RewriteResponse:
    try:
        row = rewrite_workspace.reject_rewrite(db, user_id=user.id, rewrite_id=rewrite_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _rewrite_out(row)
