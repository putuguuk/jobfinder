import pytest


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBFINDER_DB", str(tmp_path / "test.db"))
    monkeypatch.setenv("JOBFINDER_JOBS_DIR", str(tmp_path / "jobs"))
    yield tmp_path


SAMPLE_RESUME = {
    "summary": "Operations professional with 8 years of experience.",
    "skills": [{"category": "Tools", "items": ["Excel", "QuickBooks"]}],
    "experience": [{"title": "Office Manager", "employer": "Acme", "start": "2018",
                    "end": "Present", "bullets": ["Cut supply costs 12%"]}],
    "education": [{"degree": "BA Communications", "institution": "UMass", "year": "2015"}],
    "certifications": ["Notary Public — MA (2020)"],
}
