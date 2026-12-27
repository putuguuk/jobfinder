import json
from pathlib import Path

import pytest
from docx import Document
from fastapi.testclient import TestClient

from jobfinder import db, mcp_server
from jobfinder.docx_render import extract_text, render_resume
from conftest import SAMPLE_RESUME


def test_render_and_extract_roundtrip(tmp_path):
    out = render_resume(SAMPLE_RESUME, {"profile": {"full_name": "Jane Doe",
                                                     "email": "jane@example.com"}},
                        tmp_path / "r.docx")
    text = extract_text(out)
    for s in ["Jane Doe", "jane@example.com", "Office Manager", "Cut supply costs 12%",
              "UMass", "Notary Public"]:
        assert s in text


def test_mcp_render_requires_pass():
    job = json.loads(mcp_server.add_job(company="Acme", title="Ops Lead",
                                        apply_url="https://jobs.lever.co/acme/1"))
    mcp_server.save_draft(job["id"], SAMPLE_RESUME)
    with pytest.raises(Exception, match="fact_check_status"):
        mcp_server.render_resume_docx(job["id"])
    mcp_server.record_fact_check(job["id"], 1, True, "ok")
    res = json.loads(mcp_server.render_resume_docx(job["id"]))
    assert Path(res["path"]).exists()
    ready = json.loads(mcp_server.set_status(job["id"], "ready"))
    assert ready["status"] == "ready"


def test_mcp_accepts_json_strings():
    job = json.loads(mcp_server.add_job(company="Acme", title="X"))
    out = json.loads(mcp_server.update_job(job["id"], '{"salary": "$70k"}'))
    assert out["salary"] == "$70k"
    rows = json.loads(mcp_server.upsert_profile_items(
        "skills", '[{"name": "Excel"}, {"name": "Word"}]'))
    assert len(rows) == 2


def test_web_pages_render():
    from jobfinder.web.app import app
    c = TestClient(app)
    assert "Welcome" in c.get("/").text
    r = c.post("/jobs/new", data={"company": "Acme", "title": "Ops",
                                  "application_deadline": "2030-01-01",
                                  "apply_email": "hr@acme.com"}, follow_redirects=True)
    assert r.status_code == 200 and "Ops" in r.text
    job_id = db.list_jobs()[0]["id"]
    for url in ["/", "/partials/dashboard", "/jobs", "/jobs?view=list", f"/jobs/{job_id}",
                "/calendar", "/profile", "/preferences"]:
        assert c.get(url).status_code == 200, url
    r = c.post(f"/jobs/{job_id}/events", data={"type": "interview", "date": "2030-01-05",
                                                "time": "10:00"}, follow_redirects=True)
    assert r.status_code == 200
    assert db.get_job(job_id)["status"] == "interviewing"
    c.post("/profile/skills", data={"id": "", "name": "Excel", "category": "Tools"})
    assert db.get_profile()["skills"][0]["name"] == "Excel"
