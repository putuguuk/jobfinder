import json
from pathlib import Path

import pytest
from conftest import SAMPLE_RESUME
from docx import Document
from fastapi.testclient import TestClient

from jobfinder import db, mcp_server

LETTER = "Re: Ops Lead\n\nDear Hiring Committee,\n\n**Results.** I cut supply costs 12%.\n\nSincerely,\nJane Doe"


@pytest.fixture
def job_id():
    db.update_profile({"full_name": "Jane Doe", "email": "jane@example.com"})
    return db.add_job({"company": "Acme", "title": "Ops Lead",
                       "apply_url": "https://example.com/1"})["id"]


def finish(job_id, kind="cover_letter"):
    v = json.loads(mcp_server.save_letter(job_id, LETTER, kind))["version"]
    mcp_server.record_letter_review(job_id, v, 85, "ok", kind)
    mcp_server.record_letter_fact_check(job_id, v, True, "ok", kind)
    return Path(json.loads(mcp_server.render_letter(job_id, kind))["path"])


def test_render_needs_fact_check_and_review(job_id):
    mcp_server.save_letter(job_id, LETTER)
    with pytest.raises(Exception, match="fact_check_status"):
        mcp_server.render_letter(job_id)
    mcp_server.record_letter_fact_check(job_id, 1, True, "ok")
    with pytest.raises(Exception, match="never reviewed"):
        mcp_server.render_letter(job_id)


def test_cover_letter_docx(job_id):
    doc = Document(finish(job_id))
    text = "\n".join(p.text for p in doc.paragraphs)
    assert "jane@example.com" in text and "**" not in text
    assert any(r.bold and r.text == "Results." for p in doc.paragraphs for r in p.runs)


def test_rerender_keeps_the_old_file(job_id):
    first = finish(job_id)
    second = finish(job_id)
    assert first == second and len(list((first.parent / "old").iterdir())) == 1
    docs = [d for d in db.get_job(job_id)["documents"] if d["kind"] == "cover_letter"]
    assert len({d["path"] for d in docs}) == 2 and all(Path(d["path"]).exists() for d in docs)


def test_existing_letter_file_is_never_overwritten(job_id):
    folder = Path(db.get_job(job_id)["folder_path"])
    (folder / "cover_letter_v1.md").write_text("hers", encoding="utf-8")
    assert db.save_letter(job_id, LETTER)["version"] == 2
    assert (folder / "cover_letter_v1.md").read_text(encoding="utf-8") == "hers"


def test_sent_application_cannot_be_replaced(job_id):
    finish(job_id)
    db.set_status(job_id, "applied")
    with pytest.raises(Exception, match="already sent"):
        mcp_server.render_letter(job_id)


def test_ready_waits_for_an_unfinished_letter(job_id):
    mcp_server.save_draft(job_id, SAMPLE_RESUME)
    mcp_server.record_fact_check(job_id, 1, True, "ok")
    mcp_server.render_resume_docx(job_id)
    mcp_server.save_letter(job_id, LETTER)
    with pytest.raises(Exception, match="cover letter"):
        mcp_server.set_status(job_id, "ready")
    finish(job_id)
    assert json.loads(mcp_server.set_status(job_id, "ready"))["status"] == "ready"


def test_job_page_shows_letters(job_id):
    from jobfinder.web.app import app
    finish(job_id)
    finish(job_id, "form_answers")
    page = TestClient(app).get(f"/jobs/{job_id}").text
    assert "Cover Letter - Jane Doe - Acme.docx" in page
    assert "Form Answers - Jane Doe - Acme.txt" in page


def test_letters_with_other_names_are_moved_aside(job_id):
    folder = Path(db.get_job(job_id)["folder_path"])
    (folder / "Cover Letter - Jane Doe - Acme Inc.docx").write_text("old", encoding="utf-8")
    out = finish(job_id)
    assert list(folder.glob("Cover Letter*")) == [out]
    assert len(list((folder / "old").iterdir())) == 1


def test_save_reports_length(job_id):
    r = db.save_letter(job_id, "one two three", "form_answers")
    assert (r["words"], r["characters"]) == (3, 13)
