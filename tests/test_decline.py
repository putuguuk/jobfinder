"""Turning a job down: the reason is required, saved and shown, and nothing is lost."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from jobfinder import db
from jobfinder.web.app import app


def make(**kw):
    return db.add_job({"company": "Acme", "title": "Officer", "apply_email": "a@b.ca", **kw})


def test_decline_from_page_keeps_job_and_reason():
    job = make()
    db.update_job(job["id"], {"needs_attention": "Decide"})
    db.add_event({"job_id": job["id"], "type": "follow_up",
                  "starts_at": f"{date.today() + timedelta(days=2)}T09:00"})
    assert len(db.list_upcoming(14)) == 1
    c = TestClient(app)
    r = c.post(f"/jobs/{job['id']}/decline",
               data={"reason": "Pay is too low", "details": "I <need> more: 80K"})
    assert r.status_code == 200
    assert "Reason: Pay is too low. I &lt;need&gt; more: 80K" in r.text
    saved = db.get_job(job["id"])
    assert saved["status"] == "withdrawn" and not saved["needs_attention"]
    assert db.list_upcoming(14) == []
    board = c.get("/jobs").text
    assert "Not interested (1)" in board and "Why: Pay is too low" in board
    assert "Pay is too low" in c.get("/jobs?view=list").text


def test_reason_is_required():
    job = make()
    r = TestClient(app).post(f"/jobs/{job['id']}/decline", data={"reason": " ", "details": ""})
    assert "Please give a reason" in r.text
    assert db.get_job(job["id"])["status"] == "lead"


def test_restore_and_decline_again_uses_newest_reason():
    job = make()
    db.decline_job(job["id"], "first")
    with pytest.raises(db.JobFinderError):
        db.decline_job(job["id"], "twice")
    TestClient(app).post(f"/jobs/{job['id']}/restore")
    assert db.get_job(job["id"])["status"] == "lead"
    assert db.decline_reasons() == {}
    db.decline_job(job["id"], "second")
    assert db.decline_reasons()[job["id"]]["reason"] == "second"


def test_assistant_status_note_shows_as_reason():
    job = make()
    db.set_status(job["id"], "withdrawn", note="Too far", agent="assistant")
    assert "Reason: Too far" in TestClient(app).get(f"/jobs/{job['id']}").text
