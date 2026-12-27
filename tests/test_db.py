from datetime import date, timedelta
from pathlib import Path

import pytest

from jobfinder import db
from conftest import SAMPLE_RESUME


def add(**kw):
    base = {"company": "Acme", "title": "Office Manager"}
    base.update(kw)
    return db.add_job(base)


def test_add_job_creates_folder_and_posting():
    job = add(posting_url="https://example.com/job/1", description="Do things")
    assert job["status"] == "lead" and not job["duplicate"]
    posting = Path(job["folder_path"]) / "posting.md"
    assert posting.exists() and "Do things" in posting.read_text(encoding="utf-8")
    assert job["needs_apply_info"]


def test_dedupe_by_url_and_by_company_title():
    a = add(posting_url="https://Example.com/job/1?utm_source=x")
    b = db.add_job({"company": "Other", "title": "X", "posting_url": "https://example.com/job/1/"})
    assert b["duplicate"] and b["id"] == a["id"]
    c = db.add_job({"company": "acme ", "title": "office manager"})
    assert c["duplicate"] and c["id"] == a["id"]
    assert len(db.list_jobs()) == 1


def test_validation():
    with pytest.raises(db.JobFinderError):
        add(application_deadline="next friday")
    with pytest.raises(db.JobFinderError):
        add(fit_score=150)
    with pytest.raises(db.JobFinderError):
        add(apply_method="carrier pigeon")


def test_urgency_buckets():
    t = date(2026, 1, 10)
    f = lambda d: db.deadline_urgency((t + timedelta(days=d)).isoformat(), "lead", today=t)
    assert f(-1) == "overdue"
    assert f(0) == f(2) == "red"
    assert f(3) == f(7) == "amber"
    assert f(8) == "green"
    assert db.deadline_urgency("2026-01-11", "applied", today=t) == "none"
    assert db.deadline_urgency(None, "lead") == "none"


def test_ready_requires_resume_and_apply_info():
    job = add()
    with pytest.raises(db.JobFinderError, match="apply_url"):
        db.set_status(job["id"], "ready")
    db.update_job(job["id"], {"apply_url": "https://boards.greenhouse.io/acme/1"})
    with pytest.raises(db.JobFinderError, match="resume"):
        db.set_status(job["id"], "ready")


def test_draft_fact_check_review_flow():
    job = add(apply_email="jobs@acme.com")
    v1 = db.save_draft(job["id"], SAMPLE_RESUME)
    assert v1["version"] == 1 and Path(v1["path"]).exists()
    db.record_review(job["id"], 1, 72, "- add keywords")
    db.record_fact_check(job["id"], 1, False, "- '12%' not in profile")
    v2 = db.save_draft(job["id"], SAMPLE_RESUME)
    assert v2["version"] == 2
    db.record_fact_check(job["id"], 2, True, "All claims supported")
    d = db.get_draft(job["id"])
    assert d["version"] == 2 and d["fact_check_status"] == "pass"
    folder = Path(db.get_job(job["id"])["folder_path"])
    assert "FAIL" in (folder / "fact_check.md").read_text(encoding="utf-8")
    assert (folder / "review.md").exists()


def test_applied_sets_date_and_events():
    job = add()
    j = db.set_status(job["id"], "applied", force=True)
    assert j["applied_at"] == date.today().isoformat()
    soon = (date.today() + timedelta(days=2)).isoformat() + "T14:00"
    db.add_event({"job_id": job["id"], "type": "interview", "starts_at": soon})
    ups = db.list_upcoming(7)
    assert len(ups) == 1 and ups[0]["company"] == "Acme"
    with pytest.raises(db.JobFinderError):
        db.add_event({"job_id": job["id"], "type": "party", "starts_at": soon})


def test_pipeline_queue_order():
    today = date.today()
    a = add(company="A", fit_score=90)
    b = add(company="B", fit_score=50, application_deadline=(today + timedelta(days=3)).isoformat())
    c = add(company="C", fit_score=70)
    add(company="D", application_deadline=(today - timedelta(days=1)).isoformat())  # expired
    order = [j["company"] for j in db.pipeline_queue()]
    assert order == ["B", "A", "C"]


def test_profile_sections():
    db.update_profile({"full_name": "Jane Doe", "email": "jane@example.com"})
    exp = db.upsert_section_item("experience", {"employer": "Acme", "title": "Manager"})
    db.upsert_section_item("achievements", {"experience_id": exp["id"], "text": "Did X"})
    p = db.get_profile()
    assert p["profile"]["full_name"] == "Jane Doe"
    assert p["experience"][0]["achievements"][0]["text"] == "Did X"
    assert not db.profile_is_empty()
    with pytest.raises(db.JobFinderError):
        db.upsert_section_item("experience", {"employer": "A", "salary": 5})


def test_admin_reset_wipes_everything():
    from jobfinder import admin
    db.update_profile({"full_name": "Test Dev"})
    job = add(apply_email="x@y.com")
    db.save_draft(job["id"], SAMPLE_RESUME)
    assert not admin.status()["is_empty"]
    assert admin.main(["reset"]) == 1          # refuses without --yes
    assert not admin.status()["is_empty"]
    admin.reset()
    s = admin.status()
    assert s["is_empty"] and s["profile_name"] is None
