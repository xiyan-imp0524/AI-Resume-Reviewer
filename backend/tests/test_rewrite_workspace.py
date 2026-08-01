import copy

import pytest

from app.services.rewrite_workspace import (
    _path_get,
    _path_set,
    accept_rewrite,
    extract_sections,
    propose_rewrite,
    reject_rewrite,
)
from app.services.llm import MockLLMClient


def test_extract_sections_and_path_helpers():
    structured = {
        "summary": "Software engineer with experience.",
        "skills": ["Python", "FastAPI"],
        "experience": [
            {
                "title": "Developer",
                "company": "Acme",
                "bullets": ["Built APIs.", "Shipped features."],
            }
        ],
        "projects": [{"name": "Inventory", "description": "Built a FastAPI service."}],
    }
    sections = extract_sections(structured)
    assert any(s["section_key"] == "summary" for s in sections)
    assert any(s["section_key"] == "experience.0.bullets.0" for s in sections)
    assert any(s["section_key"] == "projects.0.description" for s in sections)

    data = copy.deepcopy(structured)
    assert _path_get(data, "experience.0.bullets.1") == "Shipped features."
    _path_set(data, "experience.0.bullets.0", "Improved APIs.")
    assert data["experience"][0]["bullets"][0] == "Improved APIs."


@pytest.mark.asyncio
async def test_accept_reject_rewrite_flow(monkeypatch):
    # Reuse app test DB fixture by importing after env is set in the other module pattern
    import os
    from pathlib import Path

    tmp = Path(__file__).resolve().parent / "_tmp_rewrite"
    tmp.mkdir(exist_ok=True)
    os.environ["DATABASE_URL"] = f"sqlite:///{(tmp / 'test.db').as_posix()}"
    os.environ["UPLOAD_DIR"] = str(tmp / "uploads")
    os.environ["QUEUE_BACKEND"] = "inline"
    os.environ["OLLAMA_BASE_URL"] = "http://127.0.0.1:9"

    from app.core.config import get_settings

    get_settings.cache_clear()

    from app.db.session import SessionLocal, init_db
    from app.models import AnalysisRun, Resume, User
    import secrets
    import uuid

    init_db()
    monkeypatch.setattr(
        "app.services.rewrite_workspace.get_llm_client",
        lambda settings=None, allow_mock=True: MockLLMClient(),
    )

    db = SessionLocal()
    try:
        user = User(guest_token=secrets.token_urlsafe(12))
        db.add(user)
        db.flush()
        resume = Resume(
            user_id=user.id,
            original_filename="r.txt",
            content_type="text/plain",
            storage_key="x.txt",
            file_size=10,
            extracted_text="Daniel\nDeveloped backend APIs using FastAPI.",
            structured_data={
                "summary": "Software engineer with experience.",
                "skills": ["Python", "FastAPI"],
                "experience": [
                    {
                        "title": "Developer",
                        "company": "Acme",
                        "bullets": ["Developed backend APIs using FastAPI."],
                    }
                ],
                "projects": [],
            },
        )
        db.add(resume)
        db.flush()
        run = AnalysisRun(
            user_id=user.id,
            resume_id=resume.id,
            status="completed",
            target_role="Senior Full-Stack Developer",
            progress_pct=100,
        )
        db.add(run)
        db.commit()

        proposal = await propose_rewrite(
            db,
            user_id=user.id,
            analysis_id=run.id,
            section_type="experience_bullet",
            original_text="Developed backend APIs using FastAPI.",
            instruction="Improve",
            section_key="experience.0.bullets.0",
            label="Bullet 1",
        )
        assert proposal.status == "proposed"
        assert "FastAPI" in proposal.rewritten_text

        accepted = accept_rewrite(db, user_id=user.id, rewrite_id=proposal.id)
        assert accepted.status == "accepted"

        from app.models import ResumeVersion

        version = db.query(ResumeVersion).filter(ResumeVersion.analysis_run_id == run.id).one()
        assert version.structured_data["experience"][0]["bullets"][0] == proposal.rewritten_text

        # second proposal then reject
        proposal2 = await propose_rewrite(
            db,
            user_id=user.id,
            analysis_id=run.id,
            section_type="summary",
            original_text="Software engineer with experience.",
            instruction="Improve",
            section_key="summary",
            label="Summary",
        )
        rejected = reject_rewrite(db, user_id=user.id, rewrite_id=proposal2.id)
        assert rejected.status == "rejected"
        version2 = db.query(ResumeVersion).filter(ResumeVersion.analysis_run_id == run.id).one()
        assert version2.structured_data["summary"] == "Software engineer with experience."
    finally:
        db.close()
