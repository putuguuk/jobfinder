"""JobFinder MCP server: the only way agents read/write the job database.

Run by Claude Code via .mcp.json (stdio).
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import functools

try:  # mcp >= 2
    from mcp.server.mcpserver import MCPServer as _Server
    from mcp.server.mcpserver.exceptions import ToolError
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server
    from mcp.server.fastmcp.exceptions import ToolError

from . import ROOT, db
from .docx_render import RESUME_SCHEMA_DOC, extract_text, render_letter as render_letter_docx, render_resume

mcp = _Server("jobfinder", log_level="WARNING", instructions=(
    "Job search database for this workspace. The profile tables are the user's single "
    "source of truth: resumes may only contain facts found there. Always record progress "
    "with set_status / log_activity so the dashboard stays live."))


def _tool():
    """Register a tool; rule violations reach the agent as readable errors
    (the SDK hides the text of any other exception type)."""
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            try:
                return fn(*args, **kwargs)
            except (db.JobFinderError, ValueError, FileNotFoundError, KeyError) as exc:
                raise ToolError(str(exc)) from exc
        return mcp.tool()(wrapper)
    return deco


def _j(x: Any) -> str:
    return json.dumps(x, indent=1, default=str, ensure_ascii=False)


def _parse(obj: Any) -> Any:
    if isinstance(obj, str):
        try:
            return json.loads(obj)
        except json.JSONDecodeError:
            pass
    return obj


# ------------------------------------------------------------------ profile

@_tool()
def get_profile(include_source_text: bool = False) -> str:
    """Return the user's full profile (the single source of truth): contact info,
    experience with achievements, education, skills, certifications. Set
    include_source_text=True to also get the raw text of the original resume(s),
    which the fact checker uses to verify claims."""
    return _j(db.get_profile(include_sources=include_source_text))


@_tool()
def update_profile(fields: dict) -> str:
    """Update the profile header. Allowed keys: full_name, email, phone, location,
    linkedin, website, headline, summary."""
    return _j(db.update_profile(_parse(fields)))


@_tool()
def upsert_profile_items(section: str, items: list[dict], replace_all: bool = False) -> str:
    """Add or update rows in a profile section.
    section: experience | achievements | education | skills | certifications.
    Each item without an 'id' is inserted; with an 'id' it's updated.
    replace_all=True wipes the section first (use only for a fresh resume import).
    Fields — experience: employer, title, location, start_date, end_date, description,
    sort_order (0 = most recent). achievements: experience_id, text, metrics,
    source_quote (exact words from the resume that support it). education: institution,
    degree, field, start_date, end_date, details. skills: name, category, level, years.
    certifications: name, issuer, date_obtained, expires.
    Returns the saved rows with their ids."""
    items = _parse(items)
    if replace_all:
        db.clear_section(section)
    return _j([db.upsert_section_item(section, _parse(it)) for it in items])


@_tool()
def delete_profile_item(section: str, item_id: int) -> str:
    """Delete one row from a profile section."""
    db.delete_section_item(section, item_id)
    return "deleted"


@_tool()
def extract_document_text(path: str) -> str:
    """Read a resume or document file (.docx, .pdf, .txt, .md) and return its text.
    Relative paths are resolved against the workspace (e.g. 'inbox/resume.docx')."""
    p = Path(path)
    if not p.is_absolute():
        p = ROOT / p
    return extract_text(p)


@_tool()
def save_source_document(name: str, content: str, kind: str = "resume") -> str:
    """Store the raw text of an original document (e.g. her resume) so the fact checker
    can verify claims against her own words later."""
    return _j(db.add_source_document(name, content, kind))


# ------------------------------------------------------------------ preferences

@_tool()
def get_preferences() -> str:
    """Job search preferences: target_titles, locations, remote, min_salary,
    excluded_companies, keywords, notes."""
    return _j(db.get_preferences())


@_tool()
def set_preferences(fields: dict) -> str:
    """Update job search preferences. Keys: target_titles, locations, remote (yes/no/
    hybrid/any), min_salary, excluded_companies, keywords, notes. Use comma-separated text."""
    return _j(db.set_preferences(_parse(fields)))


# ------------------------------------------------------------------ jobs

@_tool()
def add_job(company: str, title: str, posting_url: str = "", description: str = "",
            location: str = "", salary: str = "", source: str = "",
            application_deadline: str = "", fit_score: int | None = None,
            fit_notes: str = "", apply_method: str = "", apply_url: str = "",
            apply_email: str = "", apply_subject: str = "", apply_instructions: str = "",
            contact_name: str = "", notes: str = "", agent: str = "job-searcher") -> str:
    """Add a job lead (status 'lead') and create its workspace folder with posting.md.
    Call this as soon as a lead is found so it shows on the dashboard immediately.
    Duplicates (same URL or same company+title) are NOT re-added; the existing job is
    returned with duplicate=true.
    application_deadline: YYYY-MM-DD. fit_score: 0-100.
    apply_method: online_form | ats_portal | email | recruiter | other.
    apply_url: the page where she actually submits (ATS form), not just the listing.
    apply_email / apply_subject: for email applications."""
    data = {k: v for k, v in dict(
        company=company, title=title, posting_url=posting_url, description=description,
        location=location, salary=salary, source=source,
        application_deadline=application_deadline, fit_score=fit_score,
        fit_notes=fit_notes, apply_method=apply_method, apply_url=apply_url,
        apply_email=apply_email, apply_subject=apply_subject,
        apply_instructions=apply_instructions, contact_name=contact_name,
        notes=notes).items() if v not in ("", None)}
    job = db.add_job(data, agent=agent)
    job.pop("description", None)
    return _j(job)


@_tool()
def list_jobs(status: str = "", due_within_days: int | None = None, search: str = "") -> str:
    """List jobs (summary fields). status: one status or comma-separated list
    (lead, drafting, review, fact_check, ready, applied, interviewing, offer, rejected,
    withdrawn, archived). due_within_days: only jobs whose deadline is that close.
    Each job includes urgency (green/amber/red/overdue/none), days_left and
    needs_apply_info."""
    sts = [s.strip() for s in status.split(",") if s.strip()] or None
    return _j(db.list_jobs(status=sts, due_within_days=due_within_days, search=search or None))


@_tool()
def get_pipeline_queue() -> str:
    """Leads waiting for a resume, in the order to work them (urgent deadlines first,
    then best fit). Use this to pick the next wave of jobs."""
    return _j(db.pipeline_queue())


@_tool()
def get_job(job_id: int) -> str:
    """Full job record: description, apply info, events, documents, folder path."""
    return _j(db.get_job(job_id))


@_tool()
def update_job(job_id: int, fields: dict, agent: str = "assistant") -> str:
    """Update any job fields (company, title, posting_url, location, salary,
    description, application_deadline, fit_score, fit_notes, apply_method, apply_url,
    apply_email, apply_subject, apply_instructions, contact_name, needs_attention,
    notes, status...). Set needs_attention to a short plain-English note when the user
    must do or decide something; set it to "" to clear."""
    return _j(db.update_job(job_id, _parse(fields), agent=agent))


@_tool()
def set_status(job_id: int, status: str, note: str = "", agent: str = "assistant") -> str:
    """Move a job to a new status. Pipeline: lead → drafting → review → fact_check →
    ready; then applied → interviewing → offer / rejected / withdrawn / archived.
    'ready' is refused unless a rendered resume exists AND apply_url or apply_email is set."""
    return _j(db.set_status(job_id, status, note=note or None, agent=agent))


@_tool()
def log_activity(job_id: int, agent: str, action: str, detail: str = "") -> str:
    """Record a progress note on a job (shown live in the dashboard activity feed)."""
    db.log_activity(job_id, agent, action, detail)
    return "logged"


# ------------------------------------------------------------------ events

@_tool()
def add_event(type: str, starts_at: str, job_id: int | None = None, title: str = "",
              ends_at: str = "", location: str = "", notes: str = "") -> str:
    """Schedule an interview / phone_screen / call / follow_up / deadline / other.
    starts_at: local ISO datetime, e.g. 2026-01-15T14:00. location can be an address
    or a video link. If it's an interview, also set the job status to 'interviewing'."""
    data = {k: v for k, v in dict(type=type, starts_at=starts_at, job_id=job_id,
                                  title=title, ends_at=ends_at, location=location,
                                  notes=notes).items() if v not in ("", None)}
    return _j(db.add_event(data, agent="assistant"))


@_tool()
def update_event(event_id: int, fields: dict) -> str:
    """Change an event (type, title, starts_at, ends_at, location, notes,
    calendar_event_id)."""
    return _j(db.update_event(event_id, _parse(fields)))


@_tool()
def delete_event(event_id: int) -> str:
    """Delete an event."""
    db.delete_event(event_id)
    return "deleted"


@_tool()
def list_upcoming(days: int = 14) -> str:
    """Upcoming events (interviews, calls, follow-ups) in the next N days, plus jobs
    whose application deadline falls in that window."""
    return _j({"events": db.list_upcoming(days),
               "application_deadlines": db.list_jobs(status=db.OPEN_STATUSES,
                                                     due_within_days=days)})


# ------------------------------------------------------------------ resumes

@_tool()
def resume_schema() -> str:
    """The JSON structure save_draft expects."""
    return RESUME_SCHEMA_DOC


@_tool()
def save_draft(job_id: int, resume: dict) -> str:
    """Save a tailored resume draft (JSON, see resume_schema) as the next version in the
    job folder. Returns the version number."""
    return _j(db.save_draft(job_id, _parse(resume)))


@_tool()
def get_draft(job_id: int, version: int | None = None) -> str:
    """Get a resume draft (latest if version omitted) with its fact-check and review
    results."""
    return _j(db.get_draft(job_id, version))


@_tool()
def record_fact_check(job_id: int, version: int, passed: bool, notes: str) -> str:
    """Record the fact checker's verdict for a draft version. notes: markdown list of
    each problem claim, why, and what the profile actually supports."""
    return _j(db.record_fact_check(job_id, version, passed, notes))


@_tool()
def record_review(job_id: int, version: int, score: int, notes: str) -> str:
    """Record the reviewer's score (0-100) and concrete suggested edits for a draft."""
    return _j(db.record_review(job_id, version, score, notes))


@_tool()
def render_resume_docx(job_id: int, version: int | None = None) -> str:
    """Render a draft (latest if omitted) to 'Resume - <Name> - <Company>.docx' in the
    job folder. Refused unless that draft PASSED the fact check."""
    draft = db.get_draft(job_id, version)
    if draft["fact_check_status"] != "pass":
        raise db.JobFinderError(
            f"Draft v{draft['version']} has fact_check_status="
            f"{draft['fact_check_status']!r}; only fact-checked (pass) drafts can be rendered.")
    job = db.get_job(job_id)
    profile = db.get_profile()
    name = draft["resume"].get("name") or profile["profile"].get("full_name") or "Resume"
    safe = lambda s: re.sub(r'[<>:"/\\|?*]+', "", s).strip()
    out = Path(job["folder_path"]) / f"Resume - {safe(name)} - {safe(job['company'])}.docx"
    render_resume(draft["resume"], profile, out)
    return _j(db.add_resume_document(job_id, draft["version"], str(out)))


# ------------------------------------------------------------------ letters

@_tool()
def save_letter(job_id: int, text: str, kind: str = "cover_letter") -> str:
    """Save the next version of a cover letter or online-form answers.
    kind: cover_letter | form_answers. Plain text: blank line between paragraphs,
    **bold** allowed in cover letters. Don't include her name and contact block at the
    top of a cover letter; it's added from the profile. Returns the version number
    and the word and character counts."""
    return _j(db.save_letter(job_id, text, kind))


@_tool()
def get_letter(job_id: int, kind: str = "cover_letter", version: int | None = None) -> str:
    """Get a cover letter or form answers (latest if version omitted) with its review and
    fact-check results. kind: cover_letter | form_answers."""
    return _j(db.get_letter(job_id, kind, version))


@_tool()
def record_letter_review(job_id: int, version: int, score: int, notes: str,
                         kind: str = "cover_letter") -> str:
    """Record the reviewer's score (0-100) and edits for a cover letter or form answers."""
    return _j(db.record_letter_review(job_id, version, score, notes, kind))


@_tool()
def record_letter_fact_check(job_id: int, version: int, passed: bool, notes: str,
                             kind: str = "cover_letter") -> str:
    """Record the fact checker's verdict for a cover letter or form answers."""
    return _j(db.record_letter_fact_check(job_id, version, passed, notes, kind))


@_tool()
def render_letter(job_id: int, kind: str = "cover_letter", version: int | None = None) -> str:
    """Create the finished file she sends: a Word cover letter, or a .txt of form answers
    to paste. Refused unless that version PASSED the fact check, the letter has been
    reviewed, and the application hasn't been sent. Earlier finished files are moved to
    the job folder's 'old' folder so only the current one is left."""
    letter = db.letter_to_render(job_id, kind, version)
    job = db.get_job(job_id)
    profile = db.get_profile()
    safe = lambda s: re.sub(r'[<>:"/\\|?*]+', "", s).strip()
    who = f"{safe(profile['profile'].get('full_name') or 'Me')} - {safe(job['company'])}"
    name = f"Cover Letter - {who}.docx" if kind == "cover_letter" else f"Form Answers - {who}.txt"
    out = Path(job["folder_path"]) / name
    earlier = ["Cover Letter*.docx"] if kind == "cover_letter" else ["Form Answers*.txt",
                                                                     "Online form answer*.txt"]
    for prev in [p for pattern in earlier for p in out.parent.glob(pattern)]:
        old = out.parent / "old"
        old.mkdir(exist_ok=True)
        kept = old / f"{prev.stem} ({datetime.now():%Y-%m-%d %H%M%S}){prev.suffix}"
        prev.rename(kept)
        db.move_document(str(prev), str(kept))
    if kind == "cover_letter":
        render_letter_docx(letter["text"], profile, out)
    else:
        out.write_text(letter["text"] + "\n", encoding="utf-8")
    return _j(db.add_letter_document(job_id, kind, letter["version"], str(out)))


@_tool()
def dashboard_summary() -> str:
    """Quick overview: counts by status, ready-to-apply jobs, urgent deadlines, jobs
    needing attention, upcoming events. Good for 'what's going on?' questions."""
    return _j({
        "counts": db.status_counts(),
        "ready_to_apply": db.list_jobs(status="ready"),
        "deadlines_within_7_days": db.list_jobs(status=db.OPEN_STATUSES, due_within_days=7),
        "needs_attention": [j for j in db.list_jobs(status=db.ACTIVE_STATUSES)
                            if j["needs_attention"]],
        "upcoming_events": db.list_upcoming(14),
        "dashboard_url": "http://127.0.0.1:8765",
    })


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
