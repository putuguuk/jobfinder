"""Render a structured resume (JSON) to a clean, ATS-friendly .docx."""
from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ACCENT = RGBColor(0x1F, 0x3A, 0x5F)

RESUME_SCHEMA_DOC = """
{
  "name": "Full Name",                       # optional: defaults to profile
  "headline": "Senior Project Manager",      # optional one-liner under the name
  "contact": {"email": "", "phone": "", "location": "", "links": ["linkedin.com/in/..."]},
  "summary": "2-4 sentence tailored summary",
  "skills": [{"category": "Tools", "items": ["Excel", "Jira"]}],   # or a flat list of strings
  "experience": [
    {"title": "", "employer": "", "location": "", "start": "2019", "end": "Present",
     "bullets": ["Achievement-focused bullet", "..."]}
  ],
  "education": [{"degree": "", "institution": "", "year": "", "details": ""}],
  "certifications": ["Name — Issuer (Year)"],
  "extra_sections": [{"heading": "Volunteer", "items": ["..."]}]
}
"""


def _bottom_border(paragraph) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), "1F3A5F")
    borders.append(bottom)
    p_pr.append(borders)


def _spacing(paragraph, before: float = 0, after: float = 0) -> None:
    pf = paragraph.paragraph_format
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)


def _heading(doc, text: str) -> None:
    p = doc.add_paragraph()
    _spacing(p, before=8, after=3)
    run = p.add_run(text.upper())
    run.bold = True
    run.font.size = Pt(11)
    run.font.color.rgb = ACCENT
    _bottom_border(p)


def _bullet(doc, text: str) -> None:
    p = doc.add_paragraph(style="List Bullet")
    _spacing(p, after=1)
    p.add_run(text)


def render_resume(resume: dict, profile: dict, out_path: str | Path) -> Path:
    prof = profile.get("profile", {}) if "profile" in profile else profile
    contact = resume.get("contact") or {}

    doc = Document()
    for s in doc.sections:
        s.top_margin = s.bottom_margin = Inches(0.6)
        s.left_margin = s.right_margin = Inches(0.7)
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    normal.font.size = Pt(10.5)

    # Header
    name = resume.get("name") or prof.get("full_name") or ""
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _spacing(p, after=0)
    r = p.add_run(name)
    r.bold = True
    r.font.size = Pt(20)
    r.font.color.rgb = ACCENT

    headline = resume.get("headline") or prof.get("headline")
    if headline:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _spacing(p, after=0)
        r = p.add_run(headline)
        r.font.size = Pt(11.5)

    bits = [contact.get("email") or prof.get("email"),
            contact.get("phone") or prof.get("phone"),
            contact.get("location") or prof.get("location")]
    links = contact.get("links") or [x for x in (prof.get("linkedin"), prof.get("website")) if x]
    bits += list(links)
    bits = [b for b in bits if b]
    if bits:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _spacing(p, after=4)
        r = p.add_run("  |  ".join(bits))
        r.font.size = Pt(9.5)

    if resume.get("summary"):
        _heading(doc, "Summary")
        p = doc.add_paragraph(resume["summary"])
        _spacing(p, after=2)

    skills = resume.get("skills") or []
    if skills:
        _heading(doc, "Skills")
        if all(isinstance(s, str) for s in skills):
            p = doc.add_paragraph(", ".join(skills))
            _spacing(p, after=2)
        else:
            for group in skills:
                p = doc.add_paragraph()
                _spacing(p, after=1)
                if group.get("category"):
                    p.add_run(f"{group['category']}: ").bold = True
                p.add_run(", ".join(group.get("items", [])))

    exp = resume.get("experience") or []
    if exp:
        _heading(doc, "Experience")
        for job in exp:
            p = doc.add_paragraph()
            _spacing(p, before=4, after=0)
            p.paragraph_format.tab_stops.add_tab_stop(Inches(7.1), alignment=2)  # right
            left = job.get("title", "")
            if job.get("employer"):
                left = f"{left} — {job['employer']}" if left else job["employer"]
            p.add_run(left).bold = True
            dates = " – ".join(x for x in (job.get("start"), job.get("end")) if x)
            if dates:
                p.add_run(f"\t{dates}")
            if job.get("location"):
                p2 = doc.add_paragraph()
                _spacing(p2, after=1)
                r = p2.add_run(job["location"])
                r.italic = True
                r.font.size = Pt(9.5)
            for b in job.get("bullets", []):
                _bullet(doc, b)

    edu = resume.get("education") or []
    if edu:
        _heading(doc, "Education")
        for e in edu:
            p = doc.add_paragraph()
            _spacing(p, after=1)
            p.paragraph_format.tab_stops.add_tab_stop(Inches(7.1), alignment=2)
            left = ", ".join(x for x in (e.get("degree"), e.get("institution")) if x)
            p.add_run(left).bold = True
            if e.get("year"):
                p.add_run(f"\t{e['year']}")
            if e.get("details"):
                d = doc.add_paragraph(e["details"])
                _spacing(d, after=1)

    certs = resume.get("certifications") or []
    if certs:
        _heading(doc, "Certifications")
        for cert in certs:
            _bullet(doc, cert if isinstance(cert, str) else
                    " — ".join(str(v) for v in cert.values() if v))

    for sec in resume.get("extra_sections") or []:
        if sec.get("heading") and sec.get("items"):
            _heading(doc, sec["heading"])
            for item in sec["items"]:
                _bullet(doc, item)

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out)
    return out


def render_letter(text: str, profile: dict, out_path: str | Path) -> Path:
    """Render a cover letter: name and contact header from the profile, then the text.
    Blank lines separate paragraphs, single newlines are kept, **bold** is bold."""
    prof = profile.get("profile", {}) if "profile" in profile else profile
    doc = Document()
    for s in doc.sections:
        s.page_width, s.page_height = Inches(8.5), Inches(11)
        s.top_margin = s.bottom_margin = Inches(0.8)
        s.left_margin = s.right_margin = Inches(1)
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    normal.font.size = Pt(10.5)

    p = doc.add_paragraph()
    _spacing(p, after=0)
    r = p.add_run(prof.get("full_name") or "")
    r.bold = True
    r.font.size = Pt(16)
    bits = [prof.get(k) for k in ("location", "phone", "email", "linkedin", "website")]
    p = doc.add_paragraph("  |  ".join(b for b in bits if b))
    _spacing(p, after=12)

    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip()):
        p = doc.add_paragraph()
        _spacing(p, after=7)
        for i, part in enumerate(re.split(r"\*\*(.+?)\*\*", block.strip())):
            if part:
                p.add_run(part).bold = bool(i % 2)

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out)
    return out


def extract_text(path: str | Path) -> str:
    """Pull plain text out of a .docx, .pdf, .txt or .md file."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"File not found: {p}")
    ext = p.suffix.lower()
    if ext == ".docx":
        d = Document(p)
        parts = [para.text for para in d.paragraphs]
        for table in d.tables:
            for row in table.rows:
                parts.append(" | ".join(cell.text for cell in row.cells))
        return "\n".join(x for x in parts if x.strip())
    if ext == ".pdf":
        from pypdf import PdfReader
        return "\n".join((page.extract_text() or "") for page in PdfReader(p).pages)
    if ext in (".txt", ".md", ".text"):
        return p.read_text(encoding="utf-8", errors="replace")
    raise ValueError(f"Unsupported file type '{ext}'. Use .docx, .pdf, .txt or .md "
                     "(for Google Docs, export as .docx first or use the Google connector).")
