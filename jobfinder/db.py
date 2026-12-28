"""Shared data layer for the MCP server and the web UI.

Everything goes through these functions; agents never run raw SQL.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable

from . import ROOT

# ---------------------------------------------------------------- constants

STATUSES = [
    "lead",          # found, not yet worked on
    "drafting",      # resume writer working
    "review",        # resume reviewer working
    "fact_check",    # fact checker working (final gate)
    "ready",         # resume done + apply info present -> she can apply
    "applied",
    "interviewing",
    "offer",
    "rejected",
    "withdrawn",
    "archived",
]
PIPELINE_STATUSES = ["lead", "drafting", "review", "fact_check"]
OPEN_STATUSES = PIPELINE_STATUSES + ["ready"]          # deadline still matters
ACTIVE_STATUSES = OPEN_STATUSES + ["applied", "interviewing", "offer"]
APPLY_METHODS = ["online_form", "ats_portal", "email", "recruiter", "other"]
# Letters are versioned like resumes. In documents.kind, "<kind>_draft" is a working
# version and "<kind>" is the finished file she sends.
LETTER_KINDS = {"cover_letter": "cover letter", "form_answers": "form answers"}
SENT_STATUSES = ["applied", "interviewing", "offer", "rejected"]
EVENT_TYPES = ["interview", "phone_screen", "call", "follow_up", "deadline", "other"]

PROFILE_FIELDS = ["full_name", "email", "phone", "location", "linkedin", "website",
                  "headline", "summary"]
SECTION_FIELDS: dict[str, list[str]] = {
    "experience": ["employer", "title", "location", "start_date", "end_date",
                   "description", "sort_order"],
    "achievements": ["experience_id", "text", "metrics", "source_quote"],
    "education": ["institution", "degree", "field", "start_date", "end_date", "details"],
    "skills": ["name", "category", "level", "years"],
    "certifications": ["name", "issuer", "date_obtained", "expires"],
}
PREFERENCE_FIELDS = ["target_titles", "locations", "remote", "min_salary",
                     "excluded_companies", "keywords", "notes"]
JOB_FIELDS = ["company", "title", "posting_url", "location", "salary", "source",
              "description", "date_found", "application_deadline", "status",
              "fit_score", "fit_notes", "apply_method", "apply_url", "apply_email",
              "apply_subject", "apply_instructions", "contact_name", "needs_attention",
              "applied_at", "notes"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS profile (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    full_name TEXT, email TEXT, phone TEXT, location TEXT, linkedin TEXT, website TEXT,
    headline TEXT, summary TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS experience (
    id INTEGER PRIMARY KEY, employer TEXT NOT NULL, title TEXT, location TEXT,
    start_date TEXT, end_date TEXT, description TEXT, sort_order INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS achievements (
    id INTEGER PRIMARY KEY,
    experience_id INTEGER REFERENCES experience(id) ON DELETE SET NULL,
    text TEXT NOT NULL, metrics TEXT, source_quote TEXT
);
CREATE TABLE IF NOT EXISTS education (
    id INTEGER PRIMARY KEY, institution TEXT NOT NULL, degree TEXT, field TEXT,
    start_date TEXT, end_date TEXT, details TEXT
);
CREATE TABLE IF NOT EXISTS skills (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, category TEXT, level TEXT, years TEXT
);
CREATE TABLE IF NOT EXISTS certifications (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, issuer TEXT, date_obtained TEXT, expires TEXT
);
CREATE TABLE IF NOT EXISTS source_documents (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, kind TEXT, content TEXT NOT NULL,
    added_at TEXT
);
CREATE TABLE IF NOT EXISTS preferences (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    target_titles TEXT, locations TEXT, remote TEXT, min_salary TEXT,
    excluded_companies TEXT, keywords TEXT, notes TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY,
    company TEXT NOT NULL, title TEXT NOT NULL, posting_url TEXT, location TEXT,
    salary TEXT, source TEXT, description TEXT, date_found TEXT,
    application_deadline TEXT, status TEXT NOT NULL DEFAULT 'lead',
    fit_score INTEGER, fit_notes TEXT,
    apply_method TEXT, apply_url TEXT, apply_email TEXT, apply_subject TEXT,
    apply_instructions TEXT, contact_name TEXT,
    needs_attention TEXT, applied_at TEXT, notes TEXT, folder TEXT,
    created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    job_id INTEGER REFERENCES jobs(id) ON DELETE CASCADE,
    type TEXT NOT NULL, title TEXT, starts_at TEXT NOT NULL, ends_at TEXT,
    location TEXT, notes TEXT, calendar_event_id TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY,
    job_id INTEGER REFERENCES jobs(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,            -- draft | resume
    version INTEGER NOT NULL,
    path TEXT NOT NULL,
    fact_check_status TEXT,        -- pass | fail | NULL
    fact_check_notes TEXT,
    review_score INTEGER,
    review_notes TEXT,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS activity_log (
    id INTEGER PRIMARY KEY,
    job_id INTEGER REFERENCES jobs(id) ON DELETE CASCADE,
    agent TEXT, action TEXT, detail TEXT, ts TEXT
);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
CREATE INDEX IF NOT EXISTS idx_events_start ON events(starts_at);
CREATE INDEX IF NOT EXISTS idx_activity_job ON activity_log(job_id, ts);
"""


class JobFinderError(ValueError):
    """Raised for rule violations; message is meant to be read by an agent or user."""


# ---------------------------------------------------------------- connection

def db_path() -> Path:
    return Path(os.environ.get("JOBFINDER_DB", ROOT / "data" / "jobfinder.db"))


def jobs_dir() -> Path:
    return Path(os.environ.get("JOBFINDER_JOBS_DIR", ROOT / "jobs"))


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


@contextmanager
def connect():
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 30000")
    try:
        conn.executescript(SCHEMA)
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _rows(cur: Iterable[sqlite3.Row]) -> list[dict]:
    return [dict(r) for r in cur]


def _clean(data: dict, allowed: list[str]) -> dict:
    unknown = set(data) - set(allowed) - {"id"}
    if unknown:
        raise JobFinderError(f"Unknown field(s): {sorted(unknown)}. Allowed: {allowed}")
    out = {}
    for k, v in data.items():
        if k == "id":
            continue
        if isinstance(v, (list, dict)):
            v = json.dumps(v)
        if isinstance(v, str):
            v = v.strip()
            if v == "":
                v = None
        out[k] = v
    return out


# ---------------------------------------------------------------- profile

def get_profile(include_sources: bool = False) -> dict:
    with connect() as c:
        prof = c.execute("SELECT * FROM profile WHERE id = 1").fetchone()
        result: dict[str, Any] = {"profile": dict(prof) if prof else {}}
        result["experience"] = _rows(c.execute(
            "SELECT * FROM experience ORDER BY sort_order, start_date DESC"))
        achievements = _rows(c.execute("SELECT * FROM achievements ORDER BY id"))
        for exp in result["experience"]:
            exp["achievements"] = [a for a in achievements if a["experience_id"] == exp["id"]]
        result["other_achievements"] = [a for a in achievements if a["experience_id"] is None]
        result["education"] = _rows(c.execute("SELECT * FROM education ORDER BY end_date DESC"))
        result["skills"] = _rows(c.execute("SELECT * FROM skills ORDER BY category, name"))
        result["certifications"] = _rows(c.execute("SELECT * FROM certifications ORDER BY id"))
        if include_sources:
            result["source_documents"] = _rows(c.execute("SELECT * FROM source_documents"))
        else:
            result["source_documents"] = _rows(c.execute(
                "SELECT id, name, kind, added_at, length(content) AS chars FROM source_documents"))
    return result


def profile_is_empty() -> bool:
    with connect() as c:
        p = c.execute("SELECT full_name FROM profile WHERE id=1").fetchone()
        n = c.execute("SELECT count(*) FROM experience").fetchone()[0]
    return not (p and p["full_name"]) and n == 0


def update_profile(data: dict) -> dict:
    data = _clean(data, PROFILE_FIELDS)
    with connect() as c:
        c.execute("INSERT OR IGNORE INTO profile (id) VALUES (1)")
        if data:
            sets = ", ".join(f"{k} = ?" for k in data)
            c.execute(f"UPDATE profile SET {sets}, updated_at = ? WHERE id = 1",
                      [*data.values(), now()])
        return dict(c.execute("SELECT * FROM profile WHERE id = 1").fetchone())


def upsert_section_item(section: str, item: dict) -> dict:
    """Insert (no id) or update (with id) one row in a profile list section."""
    if section not in SECTION_FIELDS:
        raise JobFinderError(f"Unknown section '{section}'. Use one of {list(SECTION_FIELDS)}")
    item_id = item.get("id")
    data = _clean(item, SECTION_FIELDS[section])
    with connect() as c:
        if item_id:
            if data:
                sets = ", ".join(f"{k} = ?" for k in data)
                cur = c.execute(f"UPDATE {section} SET {sets} WHERE id = ?",
                                [*data.values(), item_id])
                if cur.rowcount == 0:
                    raise JobFinderError(f"No {section} item with id {item_id}")
        else:
            cols = ", ".join(data)
            qs = ", ".join("?" for _ in data)
            item_id = c.execute(f"INSERT INTO {section} ({cols}) VALUES ({qs})",
                                list(data.values())).lastrowid
        return dict(c.execute(f"SELECT * FROM {section} WHERE id = ?", (item_id,)).fetchone())


def delete_section_item(section: str, item_id: int) -> None:
    if section not in SECTION_FIELDS:
        raise JobFinderError(f"Unknown section '{section}'")
    with connect() as c:
        c.execute(f"DELETE FROM {section} WHERE id = ?", (item_id,))


def clear_section(section: str) -> None:
    if section not in SECTION_FIELDS:
        raise JobFinderError(f"Unknown section '{section}'")
    with connect() as c:
        c.execute(f"DELETE FROM {section}")


def add_source_document(name: str, content: str, kind: str = "resume") -> dict:
    with connect() as c:
        i = c.execute("INSERT INTO source_documents (name, kind, content, added_at) "
                      "VALUES (?, ?, ?, ?)", (name, kind, content, now())).lastrowid
        return {"id": i, "name": name, "kind": kind, "chars": len(content)}


# ---------------------------------------------------------------- preferences

def get_preferences() -> dict:
    with connect() as c:
        r = c.execute("SELECT * FROM preferences WHERE id = 1").fetchone()
    return dict(r) if r else {k: None for k in PREFERENCE_FIELDS}


def set_preferences(data: dict) -> dict:
    data = _clean(data, PREFERENCE_FIELDS)
    with connect() as c:
        c.execute("INSERT OR IGNORE INTO preferences (id) VALUES (1)")
        if data:
            sets = ", ".join(f"{k} = ?" for k in data)
            c.execute(f"UPDATE preferences SET {sets}, updated_at = ? WHERE id = 1",
                      [*data.values(), now()])
        return dict(c.execute("SELECT * FROM preferences WHERE id = 1").fetchone())


# ---------------------------------------------------------------- jobs

def _slug(text: str, n: int = 30) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "-", text or "").strip("-")
    return s[:n].strip("-") or "x"


def _norm_url(url: str | None) -> str | None:
    if not url:
        return None
    u = url.strip().split("#")[0]
    u = re.sub(r"[?&](utm_[^=&]+|ref|refId|trk|trackingId)=[^&]*", "", u)
    return u.rstrip("/?&").lower()


def find_duplicate(company: str, title: str, posting_url: str | None) -> dict | None:
    with connect() as c:
        rows = _rows(c.execute("SELECT id, company, title, posting_url, status FROM jobs"))
    nu = _norm_url(posting_url)
    for r in rows:
        if nu and _norm_url(r["posting_url"]) == nu:
            return r
        if (r["company"] or "").strip().lower() == (company or "").strip().lower() and \
           (r["title"] or "").strip().lower() == (title or "").strip().lower():
            return r
    return None


def _write_posting(job: dict) -> None:
    folder = jobs_dir() / job["folder"]
    folder.mkdir(parents=True, exist_ok=True)
    lines = [f"# {job['title']} — {job['company']}", ""]
    for label, key in [("Location", "location"), ("Salary", "salary"),
                       ("Posting", "posting_url"), ("Deadline", "application_deadline"),
                       ("Apply via", "apply_method"), ("Apply URL", "apply_url"),
                       ("Apply email", "apply_email"), ("Email subject", "apply_subject"),
                       ("Apply instructions", "apply_instructions"),
                       ("Fit score", "fit_score"), ("Fit notes", "fit_notes"),
                       ("Source", "source"), ("Found", "date_found")]:
        if job.get(key) not in (None, ""):
            lines.append(f"- **{label}:** {job[key]}")
    lines += ["", "## Description", "", job.get("description") or "_(not captured)_", ""]
    (folder / "posting.md").write_text("\n".join(lines), encoding="utf-8")


def add_job(data: dict, agent: str = "system") -> dict:
    """Add a job lead. Returns the job; if it's a duplicate returns the existing one
    with duplicate=True instead of inserting."""
    data = dict(data)
    if not data.get("company") or not data.get("title"):
        raise JobFinderError("company and title are required")
    dup = find_duplicate(data["company"], data["title"], data.get("posting_url"))
    if dup:
        job = get_job(dup["id"])
        job["duplicate"] = True
        return job
    data.setdefault("status", "lead")
    data.setdefault("date_found", date.today().isoformat())
    _validate_job_fields(data)
    data = _clean(data, JOB_FIELDS)
    with connect() as c:
        cols = ", ".join(data)
        qs = ", ".join("?" for _ in data)
        job_id = c.execute(
            f"INSERT INTO jobs ({cols}, created_at, updated_at) VALUES ({qs}, ?, ?)",
            [*data.values(), now(), now()]).lastrowid
        folder = f"{job_id:04d}-{_slug(data['company'])}-{_slug(data['title'])}"
        c.execute("UPDATE jobs SET folder = ? WHERE id = ?", (folder, job_id))
        c.execute("INSERT INTO activity_log (job_id, agent, action, detail, ts) "
                  "VALUES (?, ?, 'added', ?, ?)",
                  (job_id, agent, f"Lead added from {data.get('source') or 'unknown source'}",
                   now()))
    job = get_job(job_id)
    _write_posting(job)
    job["duplicate"] = False
    return job


def _validate_job_fields(data: dict) -> None:
    if "status" in data and data["status"] not in STATUSES:
        raise JobFinderError(f"Invalid status '{data['status']}'. Use one of {STATUSES}")
    if data.get("apply_method") and data["apply_method"] not in APPLY_METHODS:
        raise JobFinderError(f"Invalid apply_method. Use one of {APPLY_METHODS}")
    for key in ("application_deadline", "date_found", "applied_at"):
        v = data.get(key)
        if v:
            try:
                date.fromisoformat(str(v)[:10])
            except ValueError:
                raise JobFinderError(f"{key} must be an ISO date like 2026-01-31, got '{v}'")
    fs = data.get("fit_score")
    if fs not in (None, ""):
        try:
            fs = int(fs)
        except (TypeError, ValueError):
            raise JobFinderError("fit_score must be a whole number 0-100")
        if not 0 <= fs <= 100:
            raise JobFinderError("fit_score must be 0-100")
        data["fit_score"] = fs


def get_job(job_id: int) -> dict:
    with connect() as c:
        r = c.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if not r:
            raise JobFinderError(f"No job with id {job_id}")
        job = dict(r)
        job["events"] = _rows(c.execute(
            "SELECT * FROM events WHERE job_id = ? ORDER BY starts_at", (job_id,)))
        job["documents"] = _rows(c.execute(
            "SELECT * FROM documents WHERE job_id = ? ORDER BY kind, version", (job_id,)))
    job["folder_path"] = str(jobs_dir() / job["folder"]) if job.get("folder") else None
    job["needs_apply_info"] = not (job.get("apply_url") or job.get("apply_email"))
    job["urgency"] = deadline_urgency(job.get("application_deadline"), job["status"])
    job["days_left"] = days_left(job.get("application_deadline"))
    return job


def _decorate(job: dict) -> dict:
    job["needs_apply_info"] = not (job.get("apply_url") or job.get("apply_email"))
    job["urgency"] = deadline_urgency(job.get("application_deadline"), job["status"])
    job["days_left"] = days_left(job.get("application_deadline"))
    return job


def list_jobs(status: str | list[str] | None = None, due_within_days: int | None = None,
              search: str | None = None) -> list[dict]:
    q = ("SELECT id, company, title, location, salary, status, fit_score, "
         "application_deadline, posting_url, apply_method, apply_url, apply_email, "
         "apply_subject, apply_instructions, needs_attention, folder, date_found, "
         "applied_at, updated_at FROM jobs")
    where, params = [], []
    if status:
        sts = [status] if isinstance(status, str) else list(status)
        bad = [s for s in sts if s not in STATUSES]
        if bad:
            raise JobFinderError(f"Invalid status {bad}. Use {STATUSES}")
        where.append(f"status IN ({','.join('?' for _ in sts)})")
        params += sts
    if search:
        where.append("(company LIKE ? OR title LIKE ? OR location LIKE ?)")
        params += [f"%{search}%"] * 3
    if where:
        q += " WHERE " + " AND ".join(where)
    q += (" ORDER BY CASE WHEN application_deadline IS NULL THEN 1 ELSE 0 END, "
          "application_deadline, fit_score DESC, id")
    with connect() as c:
        jobs = [_decorate(j) for j in _rows(c.execute(q, params))]
    if due_within_days is not None:
        jobs = [j for j in jobs if j["days_left"] is not None and j["days_left"] <= due_within_days]
    return jobs


def pipeline_queue() -> list[dict]:
    """Leads in the order the orchestrator should work them: nearest deadline first
    (within 14 days), then highest fit, then oldest."""
    jobs = list_jobs(status="lead")
    def key(j):
        dl = j["days_left"]
        urgent = dl is not None and 0 <= dl <= 14
        return (0 if urgent else 1, dl if urgent else 0, -(j["fit_score"] or 0), j["id"])
    return sorted([j for j in jobs if (j["days_left"] is None or j["days_left"] >= 0)], key=key)


def update_job(job_id: int, data: dict, agent: str = "system") -> dict:
    data = dict(data)
    if "status" in data:
        status = data.pop("status")
        if data:
            update_job(job_id, data, agent)
        return set_status(job_id, status, agent=agent)
    _validate_job_fields(data)
    data = _clean(data, JOB_FIELDS)
    if not data:
        return get_job(job_id)
    with connect() as c:
        sets = ", ".join(f"{k} = ?" for k in data)
        cur = c.execute(f"UPDATE jobs SET {sets}, updated_at = ? WHERE id = ?",
                        [*data.values(), now(), job_id])
        if cur.rowcount == 0:
            raise JobFinderError(f"No job with id {job_id}")
        c.execute("INSERT INTO activity_log (job_id, agent, action, detail, ts) "
                  "VALUES (?, ?, 'updated', ?, ?)",
                  (job_id, agent, "Changed: " + ", ".join(data), now()))
    job = get_job(job_id)
    if job.get("folder") and set(data) & {"description", "apply_url", "apply_email",
                                          "apply_subject", "apply_instructions",
                                          "application_deadline", "apply_method",
                                          "fit_score", "fit_notes", "salary", "location"}:
        _write_posting(job)
    return job


def set_status(job_id: int, status: str, note: str | None = None, agent: str = "system",
               force: bool = False) -> dict:
    if status not in STATUSES:
        raise JobFinderError(f"Invalid status '{status}'. Use one of {STATUSES}")
    job = get_job(job_id)
    if status == "ready" and not force:
        problems = []
        if job["needs_apply_info"]:
            problems.append("no apply_url or apply_email — find where she submits, "
                            "or set needs_attention explaining what's missing")
        if not any(d["kind"] == "resume" for d in job["documents"]):
            problems.append("no rendered resume — run render_resume_docx after the "
                            "fact check passes")
        for kind, label in LETTER_KINDS.items():
            drafts = [d["version"] for d in job["documents"] if d["kind"] == f"{kind}_draft"]
            done = [d["version"] for d in job["documents"] if d["kind"] == kind]
            if drafts and max(drafts) > max(done, default=0):
                problems.append(f"the latest {label} (v{max(drafts)}) isn't finished — "
                                "review it, fact-check it, then run render_letter")
        if problems:
            raise JobFinderError("Cannot mark ready: " + "; ".join(problems))
    extra = {}
    if status == "applied" and not job.get("applied_at"):
        extra["applied_at"] = date.today().isoformat()
    if status == "ready":
        extra["needs_attention"] = None
    with connect() as c:
        sets = "".join(f", {k} = ?" for k in extra)
        c.execute(f"UPDATE jobs SET status = ?, updated_at = ?{sets} WHERE id = ?",
                  [status, now(), *extra.values(), job_id])
        c.execute("INSERT INTO activity_log (job_id, agent, action, detail, ts) "
                  "VALUES (?, ?, 'status', ?, ?)",
                  (job_id, agent, f"{job['status']} → {status}" + (f": {note}" if note else ""),
                   now()))
    return get_job(job_id)


def decline_job(job_id: int, reason: str, agent: str = "you") -> dict:
    """Mark a job 'not interested' (status withdrawn). The job and its files are kept;
    the reason is saved in its history."""
    reason = " ".join((reason or "").split())
    if not reason:
        raise JobFinderError("Please give a reason, so it's saved with the job.")
    if get_job(job_id)["status"] == "withdrawn":
        raise JobFinderError("This job is already marked not interested.")
    job = set_status(job_id, "withdrawn", note=reason, agent=agent)
    if job["needs_attention"]:
        job = update_job(job_id, {"needs_attention": ""}, agent=agent)
    return job


def restore_job(job_id: int, agent: str = "you") -> dict:
    """Bring back a job she had marked 'not interested'."""
    job = get_job(job_id)
    if job["status"] != "withdrawn":
        return job
    if job.get("applied_at"):
        status = "applied"
    elif any(d["kind"] == "resume" for d in job["documents"]) and not job["needs_apply_info"]:
        status = "ready"
    else:
        status = "lead"
    return set_status(job_id, status, note="back on the list", agent=agent)


def decline_reasons() -> dict[int, dict]:
    """{job_id: {"reason", "ts"}} for every job currently marked 'withdrawn', taken from
    the newest history entry that moved it there."""
    with connect() as c:
        rows = c.execute(
            "SELECT a.job_id, a.detail, a.ts FROM activity_log a JOIN jobs j ON j.id = a.job_id "
            "WHERE j.status = 'withdrawn' AND a.action = 'status' "
            "AND a.detail LIKE '%→ withdrawn%' ORDER BY a.id").fetchall()
    return {r["job_id"]: {"reason": r["detail"].partition("→ withdrawn")[2].lstrip(": "),
                          "ts": r["ts"]} for r in rows}


def delete_job(job_id: int) -> None:
    with connect() as c:
        c.execute("DELETE FROM jobs WHERE id = ?", (job_id,))


# ---------------------------------------------------------------- deadlines

def days_left(deadline: str | None, today: date | None = None) -> int | None:
    if not deadline:
        return None
    try:
        d = date.fromisoformat(str(deadline)[:10])
    except ValueError:
        return None
    return (d - (today or date.today())).days


def deadline_urgency(deadline: str | None, status: str = "lead",
                     today: date | None = None) -> str:
    """green (>7 days), amber (3-7), red (0-2), overdue (<0), none (no deadline or
    already applied)."""
    if status not in OPEN_STATUSES:
        return "none"
    dl = days_left(deadline, today)
    if dl is None:
        return "none"
    if dl < 0:
        return "overdue"
    if dl <= 2:
        return "red"
    if dl <= 7:
        return "amber"
    return "green"


# ---------------------------------------------------------------- events

def add_event(data: dict, agent: str = "system") -> dict:
    data = dict(data)
    if data.get("type") not in EVENT_TYPES:
        raise JobFinderError(f"type must be one of {EVENT_TYPES}")
    if not data.get("starts_at"):
        raise JobFinderError("starts_at is required, e.g. 2026-01-15T14:00")
    try:
        datetime.fromisoformat(data["starts_at"])
    except ValueError:
        raise JobFinderError("starts_at must be ISO format like 2026-01-15T14:00")
    allowed = ["job_id", "type", "title", "starts_at", "ends_at", "location", "notes",
               "calendar_event_id"]
    clean = _clean(data, allowed)
    with connect() as c:
        if clean.get("job_id") and not c.execute(
                "SELECT 1 FROM jobs WHERE id = ?", (clean["job_id"],)).fetchone():
            raise JobFinderError(f"No job with id {clean['job_id']}")
        cols = ", ".join(clean)
        qs = ", ".join("?" for _ in clean)
        eid = c.execute(f"INSERT INTO events ({cols}, created_at) VALUES ({qs}, ?)",
                        [*clean.values(), now()]).lastrowid
        if clean.get("job_id"):
            c.execute("INSERT INTO activity_log (job_id, agent, action, detail, ts) "
                      "VALUES (?, ?, 'event', ?, ?)",
                      (clean["job_id"], agent,
                       f"{clean['type']} scheduled {clean['starts_at']}", now()))
        return dict(c.execute("SELECT * FROM events WHERE id = ?", (eid,)).fetchone())


def update_event(event_id: int, data: dict) -> dict:
    allowed = ["type", "title", "starts_at", "ends_at", "location", "notes",
               "calendar_event_id"]
    clean = _clean(data, allowed)
    if clean.get("type") and clean["type"] not in EVENT_TYPES:
        raise JobFinderError(f"type must be one of {EVENT_TYPES}")
    if clean.get("starts_at"):
        datetime.fromisoformat(clean["starts_at"])
    with connect() as c:
        if clean:
            sets = ", ".join(f"{k} = ?" for k in clean)
            c.execute(f"UPDATE events SET {sets} WHERE id = ?", [*clean.values(), event_id])
        r = c.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
        if not r:
            raise JobFinderError(f"No event with id {event_id}")
        return dict(r)


def delete_event(event_id: int) -> None:
    with connect() as c:
        c.execute("DELETE FROM events WHERE id = ?", (event_id,))


def list_upcoming(days: int = 14, include_past_days: int = 0) -> list[dict]:
    with connect() as c:
        rows = _rows(c.execute(
            "SELECT e.*, j.company, j.title AS job_title FROM events e "
            "LEFT JOIN jobs j ON j.id = e.job_id "
            "WHERE date(e.starts_at) >= date('now', 'localtime', ?) "
            "AND date(e.starts_at) <= date('now', 'localtime', ?) "
            # no nagging about jobs she has turned down
            "AND NOT (e.type = 'follow_up' AND COALESCE(j.status, '') IN ('withdrawn', 'archived')) "
            "ORDER BY e.starts_at",
            (f"-{int(include_past_days)} days", f"+{int(days)} days")))
    return rows


# ---------------------------------------------------------------- documents

def _job_folder(job: dict) -> Path:
    folder = jobs_dir() / job["folder"]
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def save_draft(job_id: int, resume: dict, agent: str = "resume-writer") -> dict:
    if not isinstance(resume, dict):
        raise JobFinderError("resume must be a JSON object (see resume schema in CLAUDE.md)")
    job = get_job(job_id)
    version = 1 + max([d["version"] for d in job["documents"] if d["kind"] == "draft"],
                      default=0)
    path = _job_folder(job) / f"draft_v{version}.json"
    path.write_text(json.dumps(resume, indent=2, ensure_ascii=False), encoding="utf-8")
    with connect() as c:
        did = c.execute("INSERT INTO documents (job_id, kind, version, path, created_at) "
                        "VALUES (?, 'draft', ?, ?, ?)",
                        (job_id, version, str(path), now())).lastrowid
        c.execute("INSERT INTO activity_log (job_id, agent, action, detail, ts) "
                  "VALUES (?, ?, 'draft', ?, ?)",
                  (job_id, agent, f"Saved resume draft v{version}", now()))
    return {"document_id": did, "version": version, "path": str(path)}


def _draft_row(job_id: int, version: int | None) -> dict:
    with connect() as c:
        if version:
            r = c.execute("SELECT * FROM documents WHERE job_id=? AND kind='draft' AND version=?",
                          (job_id, version)).fetchone()
        else:
            r = c.execute("SELECT * FROM documents WHERE job_id=? AND kind='draft' "
                          "ORDER BY version DESC LIMIT 1", (job_id,)).fetchone()
    if not r:
        raise JobFinderError(f"No draft found for job {job_id}"
                             + (f" version {version}" if version else ""))
    return dict(r)


def get_draft(job_id: int, version: int | None = None) -> dict:
    row = _draft_row(job_id, version)
    resume = json.loads(Path(row["path"]).read_text(encoding="utf-8"))
    return {"version": row["version"], "fact_check_status": row["fact_check_status"],
            "fact_check_notes": row["fact_check_notes"], "review_score": row["review_score"],
            "review_notes": row["review_notes"], "resume": resume}


def _append_md(job: dict, filename: str, heading: str, body: str) -> None:
    p = _job_folder(job) / filename
    prev = p.read_text(encoding="utf-8") if p.exists() else ""
    p.write_text(f"{prev}## {heading}  ({now()})\n\n{body.strip()}\n\n", encoding="utf-8")


def record_fact_check(job_id: int, version: int, passed: bool, notes: str,
                      agent: str = "fact-checker") -> dict:
    row = _draft_row(job_id, version)
    status = "pass" if passed else "fail"
    with connect() as c:
        c.execute("UPDATE documents SET fact_check_status=?, fact_check_notes=? WHERE id=?",
                  (status, notes, row["id"]))
        c.execute("INSERT INTO activity_log (job_id, agent, action, detail, ts) "
                  "VALUES (?, ?, 'fact_check', ?, ?)",
                  (job_id, agent, f"Draft v{version}: {status.upper()}", now()))
    _append_md(get_job(job_id), "fact_check.md", f"Draft v{version}: {status.upper()}", notes)
    return {"version": version, "fact_check_status": status}


def record_review(job_id: int, version: int, score: int, notes: str,
                  agent: str = "resume-reviewer") -> dict:
    row = _draft_row(job_id, version)
    score = int(score)
    if not 0 <= score <= 100:
        raise JobFinderError("score must be 0-100")
    with connect() as c:
        c.execute("UPDATE documents SET review_score=?, review_notes=? WHERE id=?",
                  (score, notes, row["id"]))
        c.execute("INSERT INTO activity_log (job_id, agent, action, detail, ts) "
                  "VALUES (?, ?, 'review', ?, ?)",
                  (job_id, agent, f"Draft v{version}: score {score}/100", now()))
    _append_md(get_job(job_id), "review.md", f"Draft v{version}: {score}/100", notes)
    return {"version": version, "review_score": score}


def add_resume_document(job_id: int, version: int, path: str) -> dict:
    with connect() as c:
        did = c.execute("INSERT INTO documents (job_id, kind, version, path, "
                        "fact_check_status, created_at) VALUES (?, 'resume', ?, ?, 'pass', ?)",
                        (job_id, version, path, now())).lastrowid
        c.execute("INSERT INTO activity_log (job_id, agent, action, detail, ts) "
                  "VALUES (?, 'resume-writer', 'rendered', ?, ?)",
                  (job_id, f"Resume .docx created from draft v{version}", now()))
    return {"document_id": did, "path": path}


def _letter_label(kind: str) -> str:
    if kind not in LETTER_KINDS:
        raise JobFinderError(f"Unknown letter kind '{kind}'. Use one of {list(LETTER_KINDS)}")
    return LETTER_KINDS[kind]


def _letter_row(job_id: int, kind: str, version: int | None) -> dict:
    label = _letter_label(kind)
    q = "SELECT * FROM documents WHERE job_id=? AND kind=?"
    args: list[Any] = [job_id, f"{kind}_draft"]
    if version:
        q += " AND version=?"
        args.append(version)
    with connect() as c:
        r = c.execute(q + " ORDER BY version DESC LIMIT 1", args).fetchone()
    if not r:
        raise JobFinderError(f"No {label} found for job {job_id}"
                             + (f" version {version}" if version else ""))
    return dict(r)


def save_letter(job_id: int, text: str, kind: str = "cover_letter",
                agent: str = "cover-letter-writer") -> dict:
    label = _letter_label(kind)
    if not isinstance(text, str) or not text.strip():
        raise JobFinderError(f"The {label} text is empty")
    job = get_job(job_id)
    folder = _job_folder(job)
    version = 1 + max([d["version"] for d in job["documents"]
                       if d["kind"] == f"{kind}_draft"], default=0)
    while (folder / f"{kind}_v{version}.md").exists():  # never overwrite an older file
        version += 1
    path = folder / f"{kind}_v{version}.md"
    path.write_text(text.strip() + "\n", encoding="utf-8")
    with connect() as c:
        did = c.execute("INSERT INTO documents (job_id, kind, version, path, created_at) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (job_id, f"{kind}_draft", version, str(path), now())).lastrowid
    log_activity(job_id, agent, "draft", f"Saved {label} v{version}")
    return {"document_id": did, "kind": kind, "version": version, "path": str(path),
            "words": len(text.split()), "characters": len(text.strip())}


def get_letter(job_id: int, kind: str = "cover_letter", version: int | None = None) -> dict:
    row = _letter_row(job_id, kind, version)
    return {"kind": kind, "version": row["version"],
            "fact_check_status": row["fact_check_status"],
            "fact_check_notes": row["fact_check_notes"], "review_score": row["review_score"],
            "review_notes": row["review_notes"],
            "text": Path(row["path"]).read_text(encoding="utf-8").strip()}


def record_letter_fact_check(job_id: int, version: int, passed: bool, notes: str,
                             kind: str = "cover_letter", agent: str = "fact-checker") -> dict:
    row = _letter_row(job_id, kind, version)
    status = "pass" if passed else "fail"
    with connect() as c:
        c.execute("UPDATE documents SET fact_check_status=?, fact_check_notes=? WHERE id=?",
                  (status, notes, row["id"]))
    heading = f"{_letter_label(kind).capitalize()} v{row['version']}: {status.upper()}"
    log_activity(job_id, agent, "fact_check", heading)
    _append_md(get_job(job_id), "fact_check.md", heading, notes)
    return {"kind": kind, "version": row["version"], "fact_check_status": status}


def record_letter_review(job_id: int, version: int, score: int, notes: str,
                         kind: str = "cover_letter", agent: str = "resume-reviewer") -> dict:
    row = _letter_row(job_id, kind, version)
    score = int(score)
    if not 0 <= score <= 100:
        raise JobFinderError("score must be 0-100")
    with connect() as c:
        c.execute("UPDATE documents SET review_score=?, review_notes=? WHERE id=?",
                  (score, notes, row["id"]))
    heading = f"{_letter_label(kind).capitalize()} v{row['version']}: {score}/100"
    log_activity(job_id, agent, "review", heading)
    _append_md(get_job(job_id), "review.md", heading, notes)
    return {"kind": kind, "version": row["version"], "review_score": score}


def letter_to_render(job_id: int, kind: str, version: int | None = None) -> dict:
    """The letter version to turn into a finished file, or a readable refusal."""
    row = _letter_row(job_id, kind, version)
    label = f"{_letter_label(kind)} v{row['version']}"
    job = get_job(job_id)
    if job["status"] in SENT_STATUSES:
        raise JobFinderError(f"This application was already sent (status {job['status']}), "
                             f"so the finished {_letter_label(kind)} can't be replaced.")
    if row["fact_check_status"] != "pass":
        raise JobFinderError(f"The {label} has fact_check_status={row['fact_check_status']!r}; "
                             "only fact-checked (pass) versions can be finished.")
    if not any(d["review_score"] is not None for d in job["documents"]
               if d["kind"] == f"{kind}_draft"):
        raise JobFinderError(f"The {label} was never reviewed. Run resume-reviewer on it first.")
    return get_letter(job_id, kind, row["version"])


def move_document(old_path: str, new_path: str) -> None:
    with connect() as c:
        c.execute("UPDATE documents SET path=? WHERE path=?", (new_path, old_path))


def add_letter_document(job_id: int, kind: str, version: int, path: str) -> dict:
    with connect() as c:
        did = c.execute("INSERT INTO documents (job_id, kind, version, path, "
                        "fact_check_status, created_at) VALUES (?, ?, ?, ?, 'pass', ?)",
                        (job_id, kind, version, path, now())).lastrowid
    log_activity(job_id, "cover-letter-writer", "rendered",
                 f"Finished {_letter_label(kind)} created from v{version}")
    return {"document_id": did, "path": path}


def get_document(doc_id: int) -> dict:
    with connect() as c:
        r = c.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
    if not r:
        raise JobFinderError(f"No document {doc_id}")
    return dict(r)


def latest_resume(job_id: int) -> dict | None:
    with connect() as c:
        r = c.execute("SELECT * FROM documents WHERE job_id=? AND kind='resume' "
                      "ORDER BY version DESC, id DESC LIMIT 1", (job_id,)).fetchone()
    return dict(r) if r else None


# ---------------------------------------------------------------- activity

def log_activity(job_id: int | None, agent: str, action: str, detail: str = "") -> None:
    with connect() as c:
        c.execute("INSERT INTO activity_log (job_id, agent, action, detail, ts) "
                  "VALUES (?, ?, ?, ?, ?)", (job_id, agent, action, detail, now()))


def recent_activity(limit: int = 30, job_id: int | None = None) -> list[dict]:
    with connect() as c:
        if job_id:
            return _rows(c.execute(
                "SELECT a.*, j.company, j.title FROM activity_log a LEFT JOIN jobs j "
                "ON j.id = a.job_id WHERE a.job_id = ? ORDER BY a.id DESC LIMIT ?",
                (job_id, limit)))
        return _rows(c.execute(
            "SELECT a.*, j.company, j.title FROM activity_log a LEFT JOIN jobs j "
            "ON j.id = a.job_id ORDER BY a.id DESC LIMIT ?", (limit,)))


def status_counts() -> dict[str, int]:
    with connect() as c:
        rows = c.execute("SELECT status, count(*) n FROM jobs GROUP BY status").fetchall()
    counts = {s: 0 for s in STATUSES}
    counts.update({r["status"]: r["n"] for r in rows})
    return counts
