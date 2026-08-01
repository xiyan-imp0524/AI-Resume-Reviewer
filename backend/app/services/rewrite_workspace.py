"""Multi-section rewrite workspace: list sections, propose, accept/reject, versions."""

from __future__ import annotations

import copy
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import AnalysisRun, Resume, ResumeVersion, RewriteRequest
from app.services.analysis import get_analysis
from app.services.llm import get_llm_client, safe_complete_json

REWRITE_SYSTEM = """You rewrite one resume section to be stronger and more measurable.
Return JSON only: {"rewritten_text": "..."}.
Keep facts plausible; do not invent employers. Prefer action verbs and quantified impact when reasonable.
Do not rewrite based on protected personal attributes.
"""


def _path_get(data: Any, path: str) -> Any:
    cur = data
    for part in path.split("."):
        if cur is None:
            return None
        if part.isdigit():
            idx = int(part)
            if not isinstance(cur, list) or idx >= len(cur):
                return None
            cur = cur[idx]
        else:
            if not isinstance(cur, dict):
                return None
            cur = cur.get(part)
    return cur


def _path_set(data: Any, path: str, value: Any) -> None:
    parts = path.split(".")
    cur = data
    for part in parts[:-1]:
        if part.isdigit():
            cur = cur[int(part)]
        else:
            cur = cur[part]
    last = parts[-1]
    if last.isdigit():
        cur[int(last)] = value
    else:
        cur[last] = value


def extract_sections(structured: dict[str, Any] | None) -> list[dict[str, str]]:
    """Flatten structured resume into rewriteable section items."""
    if not structured:
        return []

    sections: list[dict[str, str]] = []
    summary = structured.get("summary")
    if isinstance(summary, str) and summary.strip():
        sections.append(
            {
                "section_key": "summary",
                "section_type": "summary",
                "label": "Professional summary",
                "original_text": summary.strip(),
            }
        )

    skills = structured.get("skills")
    if isinstance(skills, list) and skills:
        text = ", ".join(str(s) for s in skills)
        sections.append(
            {
                "section_key": "skills",
                "section_type": "skills",
                "label": "Skills",
                "original_text": text,
            }
        )

    for i, exp in enumerate(structured.get("experience") or []):
        if not isinstance(exp, dict):
            continue
        title = exp.get("title") or "Role"
        company = exp.get("company") or "Company"
        bullets = exp.get("bullets") or []
        for j, bullet in enumerate(bullets):
            if not str(bullet).strip():
                continue
            sections.append(
                {
                    "section_key": f"experience.{i}.bullets.{j}",
                    "section_type": "experience_bullet",
                    "label": f"{title} @ {company} — bullet {j + 1}",
                    "original_text": str(bullet).strip(),
                }
            )

    for i, proj in enumerate(structured.get("projects") or []):
        if not isinstance(proj, dict):
            continue
        name = proj.get("name") or f"Project {i + 1}"
        desc = proj.get("description") or ""
        if desc.strip():
            sections.append(
                {
                    "section_key": f"projects.{i}.description",
                    "section_type": "project",
                    "label": f"Project: {name}",
                    "original_text": desc.strip(),
                }
            )

    return sections


def ensure_improved_version(db: Session, run: AnalysisRun) -> ResumeVersion:
    existing = (
        db.query(ResumeVersion)
        .filter(ResumeVersion.analysis_run_id == run.id)
        .order_by(ResumeVersion.version_number.desc())
        .first()
    )
    if existing:
        return existing

    resume = db.get(Resume, run.resume_id)
    base = copy.deepcopy(resume.structured_data) if resume and resume.structured_data else {}
    if not base:
        # Minimal structure so workspace still works
        base = {
            "summary": "",
            "skills": [],
            "experience": [],
            "projects": [],
        }
    version = ResumeVersion(
        resume_id=run.resume_id,
        analysis_run_id=run.id,
        version_number=1,
        label="improved",
        structured_data=base,
    )
    db.add(version)
    db.commit()
    db.refresh(version)
    return version


def list_workspace_sections(db: Session, analysis_id: UUID, user_id: UUID) -> dict[str, Any]:
    run = get_analysis(db, analysis_id, user_id)
    version = ensure_improved_version(db, run)
    sections = extract_sections(version.structured_data)
    proposals = (
        db.query(RewriteRequest)
        .filter(RewriteRequest.analysis_run_id == analysis_id)
        .order_by(RewriteRequest.created_at.desc())
        .all()
    )
    return {
        "analysis_id": analysis_id,
        "version_id": version.id,
        "version_number": version.version_number,
        "sections": sections,
        "proposals": proposals,
        "structured_data": version.structured_data,
    }


async def propose_rewrite(
    db: Session,
    *,
    user_id: UUID,
    analysis_id: UUID,
    section_type: str,
    original_text: str,
    instruction: str | None,
    section_key: str | None = None,
    label: str | None = None,
    settings: Settings | None = None,
) -> RewriteRequest:
    settings = settings or get_settings()
    run = get_analysis(db, analysis_id, user_id)
    ensure_improved_version(db, run)

    # Prefer current improved text for this section key when available
    text = original_text
    if section_key:
        version = (
            db.query(ResumeVersion)
            .filter(ResumeVersion.analysis_run_id == analysis_id)
            .order_by(ResumeVersion.version_number.desc())
            .first()
        )
        if version:
            current = _path_get(version.structured_data, section_key)
            if section_type == "skills" and isinstance(current, list):
                text = ", ".join(str(s) for s in current)
            elif isinstance(current, str) and current.strip():
                text = current.strip()

    client = get_llm_client(settings)
    payload = await safe_complete_json(
        client,
        REWRITE_SYSTEM,
        (
            f"Section type: {section_type}\n"
            f"Instruction: {instruction or 'Improve clarity and impact'}\n"
            f"Target role: {run.target_role or 'the target role'}\n\n"
            f"Original text:\n{text}\n"
        ),
    )
    rewritten = str(payload.get("rewritten_text") or "").strip()
    if not rewritten:
        raise ValueError("Rewrite produced empty text")

    row = RewriteRequest(
        analysis_run_id=run.id,
        section_type=section_type,
        section_key=section_key,
        label=label,
        status="proposed",
        original_text=text,
        rewritten_text=rewritten,
        instruction=instruction,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def accept_rewrite(db: Session, *, user_id: UUID, rewrite_id: UUID) -> RewriteRequest:
    row = db.get(RewriteRequest, rewrite_id)
    if not row:
        raise ValueError("Rewrite not found")
    run = get_analysis(db, row.analysis_run_id, user_id)
    if row.status != "proposed":
        raise ValueError(f"Rewrite is already {row.status}")

    version = ensure_improved_version(db, run)
    data = copy.deepcopy(version.structured_data or {})

    if row.section_key:
        if row.section_type == "skills":
            skills = [s.strip() for s in row.rewritten_text.split(",") if s.strip()]
            _path_set(data, row.section_key, skills)
        else:
            _path_set(data, row.section_key, row.rewritten_text)
    version.structured_data = data
    version.updated_at = datetime.now(timezone.utc)

    row.status = "accepted"
    row.decided_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return row


def reject_rewrite(db: Session, *, user_id: UUID, rewrite_id: UUID) -> RewriteRequest:
    row = db.get(RewriteRequest, rewrite_id)
    if not row:
        raise ValueError("Rewrite not found")
    get_analysis(db, row.analysis_run_id, user_id)
    if row.status != "proposed":
        raise ValueError(f"Rewrite is already {row.status}")
    row.status = "rejected"
    row.decided_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return row


def get_improved_resume(db: Session, analysis_id: UUID, user_id: UUID) -> ResumeVersion:
    run = get_analysis(db, analysis_id, user_id)
    return ensure_improved_version(db, run)
