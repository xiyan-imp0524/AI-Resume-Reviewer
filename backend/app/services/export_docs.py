"""Build downloadable PDF / DOCX artifacts for reports, resumes, and cover letters."""

from __future__ import annotations

import io
import re
from typing import Any, Literal

from docx import Document
from docx.enum.text import WD_LINE_SPACING
from docx.shared import Pt
from fpdf import FPDF

from app.models import AnalysisRun, CoverLetter

ExportFormat = Literal["pdf", "docx"]


def _safe(text: str) -> str:
    """Core PDF fonts are Latin-1; normalize fancy punctuation for portfolio export."""
    replacements = {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": "-",
        "\u2014": "-",
        "\u2026": "...",
        "\u00a0": " ",
        "\u2022": "-",
    }
    out = text or ""
    for src, dst in replacements.items():
        out = out.replace(src, dst)
    return out.encode("latin-1", "replace").decode("latin-1")


def _contact_line(contact: Any) -> str:
    if isinstance(contact, dict):
        parts = [str(v).strip() for v in contact.values() if v]
        return " · ".join(parts)
    if isinstance(contact, str):
        return contact.strip()
    return ""


def structured_resume_blocks(data: dict[str, Any] | None) -> list[tuple[str, str]]:
    """Return (kind, text) blocks: title | heading | body | bullet."""
    data = data or {}
    blocks: list[tuple[str, str]] = []

    name = str(data.get("name") or data.get("full_name") or "Improved Resume").strip()
    blocks.append(("title", name))

    contact = _contact_line(data.get("contact") or data.get("contact_info") or {})
    if contact:
        blocks.append(("body", contact))

    summary = str(data.get("summary") or "").strip()
    if summary:
        blocks.append(("heading", "Professional Summary"))
        blocks.append(("body", summary))

    skills = data.get("skills") or []
    if isinstance(skills, list) and skills:
        blocks.append(("heading", "Skills"))
        blocks.append(("body", ", ".join(str(s) for s in skills)))
    elif isinstance(skills, str) and skills.strip():
        blocks.append(("heading", "Skills"))
        blocks.append(("body", skills.strip()))

    experience = data.get("experience") or []
    if experience:
        blocks.append(("heading", "Experience"))
        for role in experience:
            if not isinstance(role, dict):
                continue
            title = role.get("title") or "Role"
            company = role.get("company") or ""
            dates = role.get("dates") or ""
            header = " · ".join(p for p in [str(title), str(company), str(dates)] if p)
            blocks.append(("body", header))
            for bullet in role.get("bullets") or []:
                blocks.append(("bullet", str(bullet)))

    projects = data.get("projects") or []
    if projects:
        blocks.append(("heading", "Projects"))
        for project in projects:
            if not isinstance(project, dict):
                continue
            pname = project.get("name") or "Project"
            desc = project.get("description") or ""
            blocks.append(("body", str(pname)))
            if desc:
                blocks.append(("bullet", str(desc)))

    education = data.get("education") or []
    if education:
        blocks.append(("heading", "Education"))
        for edu in education:
            if not isinstance(edu, dict):
                continue
            line = " · ".join(
                str(p)
                for p in [edu.get("degree"), edu.get("school"), edu.get("dates")]
                if p
            )
            if line:
                blocks.append(("body", line))

    certifications = data.get("certifications") or []
    if certifications:
        blocks.append(("heading", "Certifications"))
        for cert in certifications:
            blocks.append(("bullet", str(cert)))

    return blocks


def analysis_report_blocks(run: AnalysisRun, disclaimer: str) -> list[tuple[str, str]]:
    scores = run.scores
    blocks: list[tuple[str, str]] = [
        ("title", "ResumeSignal — Analysis Report"),
        ("body", f"Target role: {run.target_role or 'N/A'}"),
        ("body", f"Experience level: {run.experience_level or 'N/A'}"),
        ("body", f"Model: {run.model_name or 'N/A'} (prompt {run.prompt_version or 'n/a'})"),
    ]
    if scores:
        blocks.append(("heading", "Scores"))
        blocks.append(("body", f"Overall: {scores.overall_score}/100"))
        blocks.append(("body", f"Job match: {scores.job_match_score}%"))
        blocks.append(("body", f"ATS compatibility: {scores.ats_score}/100"))
        blocks.append(("heading", "Category breakdown"))
        blocks.append(("bullet", f"Content quality: {scores.content_quality}/25"))
        blocks.append(("bullet", f"Job relevance: {scores.job_relevance}/25"))
        blocks.append(("bullet", f"Achievements: {scores.achievements}/15"))
        blocks.append(("bullet", f"Skills match: {scores.skills_match}/15"))
        blocks.append(("bullet", f"Readability: {scores.readability}/10"))
        blocks.append(("bullet", f"ATS compatibility: {scores.ats_compatibility}/10"))

    blocks.append(("heading", "Strengths"))
    for s in run.strengths or []:
        blocks.append(("bullet", str(s)))
    blocks.append(("heading", "Weaknesses"))
    for w in run.weaknesses or []:
        blocks.append(("bullet", str(w)))
    blocks.append(("heading", "Matched skills"))
    for s in run.matched_skills or []:
        blocks.append(("bullet", str(s)))
    blocks.append(("heading", "Missing keywords"))
    for k in run.missing_keywords or []:
        blocks.append(("bullet", str(k)))
    blocks.append(("heading", "Recommendations"))
    for rec in run.recommendations or []:
        blocks.append(("bullet", f"[{rec.priority.upper()}] ({rec.section}) {rec.message}"))
    blocks.append(("heading", "Disclaimer"))
    blocks.append(("body", disclaimer))
    return blocks


def cover_letter_blocks(letter: CoverLetter, *, role: str | None = None) -> list[tuple[str, str]]:
    blocks: list[tuple[str, str]] = [("title", "Cover Letter")]
    meta = []
    if role:
        meta.append(f"Role: {role}")
    if letter.tone:
        meta.append(f"Tone: {letter.tone}")
    if meta:
        blocks.append(("body", " · ".join(meta)))
    body = (letter.body or "").strip()
    if not body:
        blocks.append(("body", "(No cover letter body yet.)"))
    else:
        for para in re.split(r"\n\s*\n", body):
            cleaned = para.strip()
            if cleaned:
                blocks.append(("body", cleaned))
    return blocks


class _ReportPDF(FPDF):
    def footer(self) -> None:  # noqa: D102
        self.set_y(-15)
        self.set_font("Helvetica", size=8)
        self.set_text_color(120, 120, 120)
        self.cell(0, 10, f"Page {self.page_no()}", align="C")


def blocks_to_pdf(blocks: list[tuple[str, str]]) -> bytes:
    pdf = _ReportPDF(format="Letter", unit="mm")
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()
    pdf.set_margins(18, 18, 18)

    usable = pdf.epw

    for kind, text in blocks:
        text = _safe(text).strip()
        if not text:
            continue
        pdf.set_x(pdf.l_margin)
        if kind == "title":
            pdf.set_font("Helvetica", "B", 16)
            pdf.multi_cell(usable, 8, text)
            pdf.ln(2)
        elif kind == "heading":
            pdf.ln(3)
            pdf.set_x(pdf.l_margin)
            pdf.set_font("Helvetica", "B", 12)
            pdf.multi_cell(usable, 7, text)
            pdf.ln(1)
        elif kind == "bullet":
            pdf.set_font("Helvetica", size=10)
            pdf.multi_cell(usable, 5.5, f"- {text}")
        else:
            pdf.set_font("Helvetica", size=10)
            pdf.multi_cell(usable, 5.5, text)
            pdf.ln(1)

    out = pdf.output()
    return bytes(out) if isinstance(out, (bytes, bytearray)) else out.encode("latin-1")


def blocks_to_docx(blocks: list[tuple[str, str]]) -> bytes:
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)
    pf = style.paragraph_format
    pf.space_after = Pt(4)
    pf.line_spacing_rule = WD_LINE_SPACING.SINGLE

    for kind, text in blocks:
        if kind == "title":
            p = doc.add_heading(text, level=0)
            for run in p.runs:
                run.font.size = Pt(18)
        elif kind == "heading":
            doc.add_heading(text, level=1)
        elif kind == "bullet":
            doc.add_paragraph(text, style="List Bullet")
        else:
            doc.add_paragraph(text)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def render_blocks(blocks: list[tuple[str, str]], fmt: ExportFormat) -> tuple[bytes, str, str]:
    if fmt == "pdf":
        return blocks_to_pdf(blocks), "application/pdf", "pdf"
    if fmt == "docx":
        return (
            blocks_to_docx(blocks),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "docx",
        )
    raise ValueError(f"Unsupported export format: {fmt}")


def export_analysis_report(run: AnalysisRun, disclaimer: str, fmt: ExportFormat) -> tuple[bytes, str, str]:
    return render_blocks(analysis_report_blocks(run, disclaimer), fmt)


def export_improved_resume(structured: dict[str, Any] | None, fmt: ExportFormat) -> tuple[bytes, str, str]:
    return render_blocks(structured_resume_blocks(structured), fmt)


def export_cover_letter(
    letter: CoverLetter,
    fmt: ExportFormat,
    *,
    role: str | None = None,
) -> tuple[bytes, str, str]:
    return render_blocks(cover_letter_blocks(letter, role=role), fmt)
