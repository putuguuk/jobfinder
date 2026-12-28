"""Local web dashboard for JobFinder (FastAPI + Jinja2 + htmx, no build step)."""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, Form, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .. import db

HERE = Path(__file__).resolve().parent
app = FastAPI(title="JobFinder")
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
templates = Jinja2Templates(directory=HERE / "templates")

STATUS_LABELS = {
    "lead": "New lead", "drafting": "Writing resume", "review": "In review",
    "fact_check": "Fact checking", "ready": "Ready to apply", "applied": "Applied",
    "interviewing": "Interviewing", "offer": "Offer", "rejected": "Rejected",
    "withdrawn": "Not interested", "archived": "Archived",
}
METHOD_LABELS = {"online_form": "Online form", "ats_portal": "Application portal",
                 "email": "Email", "recruiter": "Through a recruiter", "other": "Other"}
EVENT_LABELS = {"interview": "Interview", "phone_screen": "Phone screen", "call": "Call",
                "follow_up": "Follow-up", "deadline": "Deadline", "other": "Other"}


def mailto(job: dict) -> str:
    subject = job.get("apply_subject") or f"Application: {job['title']}"
    body = (f"Dear Hiring Manager,\n\nPlease find attached my resume for the "
            f"{job['title']} position at {job['company']}.\n\nThank you for your "
            f"consideration.\n")
    return f"mailto:{job['apply_email']}?subject={quote(subject)}&body={quote(body)}"


def apply_link(job: dict) -> str | None:
    if job.get("apply_method") == "email" and job.get("apply_email"):
        return mailto(job)
    if job.get("apply_url"):
        return job["apply_url"]
    if job.get("apply_email"):
        return mailto(job)
    return None


def days_text(n: int | None) -> str:
    if n is None:
        return ""
    if n < 0:
        return f"{-n} day{'s' if n != -1 else ''} overdue"
    if n == 0:
        return "due today"
    if n == 1:
        return "due tomorrow"
    return f"{n} days left"


def nice_dt(value: str | None) -> str:
    if not value:
        return ""
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return value
    if len(value) <= 10:
        return dt.strftime("%a %b %d, %Y")
    return dt.strftime("%a %b %d, %I:%M %p").replace(" 0", " ")


def nice_date(value: str | None) -> str:
    if not value:
        return ""
    try:
        return date.fromisoformat(value[:10]).strftime("%b %d, %Y")
    except ValueError:
        return value


templates.env.globals.update(
    STATUSES=db.STATUSES, STATUS_LABELS=STATUS_LABELS, APPLY_METHODS=db.APPLY_METHODS,
    METHOD_LABELS=METHOD_LABELS, EVENT_TYPES=db.EVENT_TYPES, EVENT_LABELS=EVENT_LABELS,
    PIPELINE_STATUSES=db.PIPELINE_STATUSES, apply_link=apply_link, days_text=days_text,
    SECTION_FIELDS=db.SECTION_FIELDS)
templates.env.filters["dt"] = nice_dt
templates.env.filters["d"] = nice_date


DECLINE_REASONS = ["Pay is too low", "Not a good fit for my experience", "Too many office days",
                   "Location", "French requirement", "Not the right sector",
                   "Start date doesn't work", "Contract or term"]


def render(request: Request, name: str, **ctx) -> HTMLResponse:
    return templates.TemplateResponse(request, name, ctx)


def back(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)


# ------------------------------------------------------------------ dashboard

def dashboard_context() -> dict:
    open_jobs = db.list_jobs(status=db.OPEN_STATUSES)
    with_deadline = [j for j in open_jobs if j["days_left"] is not None]
    return {
        "ready": db.list_jobs(status="ready"),
        "in_progress": db.list_jobs(status=["drafting", "review", "fact_check"]),
        "queue": db.pipeline_queue(),
        "deadlines": with_deadline,
        "attention": [j for j in db.list_jobs(status=db.ACTIVE_STATUSES)
                      if j["needs_attention"] or (j["status"] in db.OPEN_STATUSES
                                                  and j["needs_apply_info"]
                                                  and j["status"] != "lead")],
        "events": db.list_upcoming(21),
        "counts": db.status_counts(),
        "activity": db.recent_activity(15),
        "profile_empty": db.profile_is_empty(),
    }


@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request):
    return render(request, "dashboard.html", page="dashboard", **dashboard_context())


@app.get("/partials/dashboard", response_class=HTMLResponse)
def dashboard_partial(request: Request):
    return render(request, "_dashboard_body.html", **dashboard_context())


# ------------------------------------------------------------------ jobs

@app.get("/jobs", response_class=HTMLResponse)
def jobs_page(request: Request, status: str = "", q: str = "", view: str = "board"):
    sts = [status] if status else None
    jobs = db.list_jobs(status=sts, search=q or None)
    return render(request, "jobs.html", page="jobs", jobs=jobs, status=status, q=q,
                  view=view, declined=db.decline_reasons())


@app.post("/jobs/new")
def job_new(company: str = Form(...), title: str = Form(...), posting_url: str = Form(""),
            application_deadline: str = Form(""), apply_url: str = Form(""),
            apply_email: str = Form("")):
    job = db.add_job({"company": company, "title": title, "posting_url": posting_url,
                      "application_deadline": application_deadline, "apply_url": apply_url,
                      "apply_email": apply_email, "source": "added by hand"}, agent="you")
    return back(f"/jobs/{job['id']}")


@app.get("/jobs/{job_id}", response_class=HTMLResponse)
def job_detail(request: Request, job_id: int, saved: int = 0, error: str = ""):
    job = db.get_job(job_id)
    drafts = [d for d in job["documents"] if d["kind"] == "draft"]
    resumes = [d for d in job["documents"] if d["kind"] == "resume"]
    letters = [{"label": label.capitalize(),
                "files": [d for d in job["documents"] if d["kind"] == kind],
                "drafts": [d for d in job["documents"] if d["kind"] == f"{kind}_draft"]}
               for kind, label in db.LETTER_KINDS.items()]
    return render(request, "job.html", page="jobs", job=job, drafts=drafts,
                  letters=[x for x in letters if x["files"] or x["drafts"]],
                  resumes=resumes, activity=db.recent_activity(50, job_id),
                  saved=saved, error=error, reasons=DECLINE_REASONS,
                  declined=db.decline_reasons().get(job_id))


@app.post("/jobs/{job_id}/decline")
def job_decline(job_id: int, reason: str = Form(""), details: str = Form("")):
    text = ". ".join(t.strip().rstrip(".") for t in (reason, details) if t.strip())
    try:
        db.decline_job(job_id, text)
    except db.JobFinderError as e:
        return back(f"/jobs/{job_id}?error={quote(str(e))}#decline")
    return back(f"/jobs/{job_id}?saved=1")


@app.post("/jobs/{job_id}/restore")
def job_restore(job_id: int):
    db.restore_job(job_id)
    return back(f"/jobs/{job_id}?saved=1")


@app.post("/jobs/{job_id}")
async def job_save(request: Request, job_id: int):
    form = dict(await request.form())
    status = form.pop("status", None)
    data = {k: v for k, v in form.items() if k in db.JOB_FIELDS}
    try:
        db.update_job(job_id, data, agent="you")
        if status and status != db.get_job(job_id)["status"]:
            db.set_status(job_id, status, agent="you", force=True)
    except db.JobFinderError as e:
        return back(f"/jobs/{job_id}?error={quote(str(e))}")
    return back(f"/jobs/{job_id}?saved=1")


@app.post("/jobs/{job_id}/status")
def job_status(request: Request, job_id: int, status: str = Form(...),
               next: str = Form("")):
    db.set_status(job_id, status, agent="you", force=True)
    return back(next or f"/jobs/{job_id}")


@app.post("/jobs/{job_id}/clear-attention")
def job_clear_attention(job_id: int, next: str = Form("")):
    db.update_job(job_id, {"needs_attention": ""}, agent="you")
    return back(next or f"/jobs/{job_id}")


@app.post("/jobs/{job_id}/delete")
def job_delete(job_id: int):
    db.delete_job(job_id)
    return back("/jobs")


@app.post("/jobs/{job_id}/events")
def event_add(job_id: int, type: str = Form(...), date_: str = Form(..., alias="date"),
              time: str = Form(""), location: str = Form(""), notes: str = Form(""),
              title: str = Form("")):
    starts = f"{date_}T{time}" if time else f"{date_}T09:00"
    try:
        db.add_event({"job_id": job_id, "type": type, "starts_at": starts,
                      "location": location, "notes": notes, "title": title}, agent="you")
        if type in ("interview", "phone_screen"):
            job = db.get_job(job_id)
            if job["status"] in db.OPEN_STATUSES + ["applied"]:
                db.set_status(job_id, "interviewing", agent="you", force=True)
    except db.JobFinderError as e:
        return back(f"/jobs/{job_id}?error={quote(str(e))}")
    return back(f"/jobs/{job_id}#events")


@app.post("/events/{event_id}")
def event_update(event_id: int, type: str = Form(...), date_: str = Form(..., alias="date"),
                 time: str = Form(""), location: str = Form(""), notes: str = Form(""),
                 next: str = Form("/")):
    starts = f"{date_}T{time}" if time else f"{date_}T09:00"
    db.update_event(event_id, {"type": type, "starts_at": starts, "location": location,
                               "notes": notes})
    return back(next)


@app.post("/events/{event_id}/delete")
def event_delete(event_id: int, next: str = Form("/")):
    db.delete_event(event_id)
    return back(next)


@app.get("/documents/{doc_id}")
def document_download(doc_id: int):
    doc = db.get_document(doc_id)
    p = Path(doc["path"])
    if not p.exists():
        return HTMLResponse("That file is missing from the job folder.", status_code=404)
    return FileResponse(p, filename=p.name)


@app.get("/jobs/{job_id}/file/{name}")
def job_file(job_id: int, name: str):
    job = db.get_job(job_id)
    folder = Path(job["folder_path"]).resolve()
    p = (folder / name).resolve()
    if folder not in p.parents or not p.exists():
        return HTMLResponse("Not found", status_code=404)
    return FileResponse(p, filename=p.name)


# ------------------------------------------------------------------ calendar

@app.get("/calendar", response_class=HTMLResponse)
def calendar_page(request: Request):
    return render(request, "calendar.html", page="calendar",
                  events=db.list_upcoming(90, include_past_days=14),
                  deadlines=[j for j in db.list_jobs(status=db.OPEN_STATUSES)
                             if j["days_left"] is not None])


# ------------------------------------------------------------------ profile

@app.get("/profile", response_class=HTMLResponse)
def profile_page(request: Request, saved: int = 0):
    return render(request, "profile.html", page="profile", p=db.get_profile(),
                  saved=saved)


@app.post("/profile")
async def profile_save(request: Request):
    form = dict(await request.form())
    db.update_profile({k: v for k, v in form.items() if k in db.PROFILE_FIELDS})
    return back("/profile?saved=1")


@app.post("/profile/{section}")
async def profile_item_save(request: Request, section: str):
    form = dict(await request.form())
    item = {k: v for k, v in form.items() if k in db.SECTION_FIELDS.get(section, []) or k == "id"}
    if not item.get("id"):
        item.pop("id", None)
    else:
        item["id"] = int(item["id"])
    db.upsert_section_item(section, item)
    return back(f"/profile?saved=1#{section}")


@app.post("/profile/{section}/{item_id}/delete")
def profile_item_delete(section: str, item_id: int):
    db.delete_section_item(section, item_id)
    return back(f"/profile#{section}")


# ------------------------------------------------------------------ preferences

@app.get("/preferences", response_class=HTMLResponse)
def prefs_page(request: Request, saved: int = 0):
    return render(request, "preferences.html", page="preferences",
                  prefs=db.get_preferences(), saved=saved)


@app.post("/preferences")
async def prefs_save(request: Request):
    form = dict(await request.form())
    db.set_preferences({k: v for k, v in form.items() if k in db.PREFERENCE_FIELDS})
    return back("/preferences?saved=1")
