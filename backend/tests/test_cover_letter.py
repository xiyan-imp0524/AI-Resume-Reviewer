import secrets

import pytest
from httpx import ASGITransport, AsyncClient

from app.db.session import SessionLocal
from app.main import create_app
from app.models import AnalysisRun, Resume, User
from app.services import cover_letter as cover_letter_service
from app.services.llm import MockLLMClient


@pytest.mark.asyncio
async def test_cover_letter_mock_and_service(monkeypatch):
    monkeypatch.setattr(
        "app.services.cover_letter.get_llm_client",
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
            storage_key="x",
            file_size=1,
            extracted_text="Built FastAPI services and React dashboards.",
            structured_data={"summary": "Full-stack engineer", "skills": ["Python", "React"]},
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

        row = cover_letter_service.create_cover_letter_row(
            db,
            user_id=user.id,
            analysis_id=run.id,
            tone="confident",
        )
        assert row.status == "queued"

        await cover_letter_service.execute_cover_letter_job(row.id, user.id)
        db.expire_all()
        done = cover_letter_service.get_cover_letter(db, row.id, user.id)
        assert done.status == "completed"
        assert done.body
        assert "Full-Stack" in done.body or "apply" in done.body.lower()

        edited = (
            "Edited cover letter body with enough length to pass validation "
            "and show that save works end to end."
        )
        updated = cover_letter_service.update_cover_letter(
            db,
            user_id=user.id,
            cover_letter_id=row.id,
            body=edited,
        )
        assert updated.body == edited
    finally:
        db.close()


@pytest.mark.asyncio
async def test_cover_letter_api_flow(monkeypatch):
    monkeypatch.setattr(
        "app.services.analysis.get_llm_client",
        lambda settings=None, allow_mock=True: MockLLMClient(),
    )
    monkeypatch.setattr(
        "app.services.cover_letter.get_llm_client",
        lambda settings=None, allow_mock=True: MockLLMClient(),
    )

    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        files = {
            "file": (
                "daniel.txt",
                b"Daniel Chen\nPython FastAPI React AWS PostgreSQL\n" + b"experience " * 40,
                "text/plain",
            )
        }
        up = await ac.post("/api/resumes/upload", files=files)
        assert up.status_code == 200, up.text
        resume_id = up.json()["id"]

        jd = await ac.post(
            "/api/job-descriptions",
            json={
                "title": "Senior Full-Stack",
                "raw_text": "Need Python FastAPI React AWS PostgreSQL Docker CI/CD " * 3,
            },
        )
        assert jd.status_code == 200, jd.text

        analysis = await ac.post(
            "/api/analyses",
            json={
                "resume_id": resume_id,
                "job_description_id": jd.json()["id"],
                "target_role": "Senior Full-Stack Developer",
                "experience_level": "senior",
            },
        )
        assert analysis.status_code == 200, analysis.text
        data = analysis.json()
        for _ in range(30):
            if data["status"] in {"completed", "failed"}:
                break
            polled = await ac.get(f"/api/analyses/{data['id']}")
            assert polled.status_code == 200
            data = polled.json()
        assert data["status"] == "completed", data.get("error_message")

        created = await ac.post(
            "/api/cover-letters",
            json={"analysis_id": data["id"], "tone": "professional"},
        )
        assert created.status_code == 200, created.text
        letter = created.json()
        assert letter["status"] in {"queued", "generating", "completed"}

        for _ in range(30):
            if letter["status"] in {"completed", "failed"}:
                break
            polled = await ac.get(f"/api/cover-letters/{letter['id']}")
            assert polled.status_code == 200
            letter = polled.json()

        assert letter["status"] == "completed", letter.get("error_message")
        assert letter["body"]

        edited = (
            "I am writing to apply for the Senior Full-Stack Developer role. "
            "This edited letter verifies the save endpoint accepts updates."
        )
        saved = await ac.put(f"/api/cover-letters/{letter['id']}", json={"body": edited})
        assert saved.status_code == 200, saved.text
        assert saved.json()["body"] == edited

        listed = await ac.get(f"/api/analyses/{data['id']}/cover-letters")
        assert listed.status_code == 200
        assert any(row["id"] == letter["id"] for row in listed.json())
