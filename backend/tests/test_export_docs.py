from app.models import AnalysisRun, AnalysisScore, CoverLetter, Recommendation
from app.services.export_docs import (
    blocks_to_docx,
    blocks_to_pdf,
    export_analysis_report,
    export_cover_letter,
    export_improved_resume,
    structured_resume_blocks,
)


def test_structured_resume_and_pdf_docx_bytes():
    structured = {
        "name": "Daniel Chen",
        "contact": {"email": "daniel@example.com", "location": "Seattle, WA"},
        "summary": "Software engineer with experience building web applications.",
        "skills": ["Python", "FastAPI", "React"],
        "experience": [
            {
                "title": "Full-Stack Developer",
                "company": "Nimbus Labs",
                "dates": "2021 - Present",
                "bullets": ["Developed backend APIs using FastAPI."],
            }
        ],
        "education": [{"degree": "B.S. Computer Science", "school": "State University", "dates": "2018"}],
        "projects": [{"name": "Inventory API", "description": "Built a FastAPI service."}],
    }
    blocks = structured_resume_blocks(structured)
    assert any(k == "title" and "Daniel" in t for k, t in blocks)
    pdf = blocks_to_pdf(blocks)
    docx = blocks_to_docx(blocks)
    assert pdf[:4] == b"%PDF"
    assert docx[:2] == b"PK"

    content, media, ext = export_improved_resume(structured, "pdf")
    assert ext == "pdf"
    assert media == "application/pdf"
    assert content[:4] == b"%PDF"


def test_analysis_and_cover_letter_export_builders():
    run = AnalysisRun(
        target_role="Senior Full-Stack Developer",
        experience_level="senior",
        model_name="mock-llm",
        prompt_version="v1",
        strengths=["Strong Python"],
        weaknesses=["Needs Docker"],
        matched_skills=["Python"],
        missing_keywords=["Docker"],
        status="completed",
    )
    run.scores = AnalysisScore(
        content_quality=18,
        job_relevance=20,
        achievements=7,
        skills_match=12,
        readability=8,
        ats_compatibility=7,
        overall_score=72,
        job_match_score=71,
        ats_score=70,
        skill_match_pct=71,
        experience_match_pct=80,
        keyword_match_pct=75,
        responsibility_match_pct=70,
    )
    run.recommendations = [
        Recommendation(priority="critical", section="skills", message="Add Docker."),
    ]

    pdf, media, ext = export_analysis_report(run, "Demo disclaimer", "pdf")
    assert ext == "pdf" and media == "application/pdf" and pdf[:4] == b"%PDF"
    docx, media, ext = export_analysis_report(run, "Demo disclaimer", "docx")
    assert ext == "docx" and docx[:2] == b"PK"

    letter = CoverLetter(tone="professional", body="I am excited to apply.\n\nThank you.", status="completed")
    cl_pdf, _, _ = export_cover_letter(letter, "pdf", role="Senior Full-Stack Developer")
    assert cl_pdf[:4] == b"%PDF"
