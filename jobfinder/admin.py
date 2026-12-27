"""Maintenance commands.

    python -m jobfinder.admin status         # what's in the database and jobs folder
    python -m jobfinder.admin reset --yes    # wipe ALL data (profile, jobs, files) for a clean start
"""
from __future__ import annotations

import shutil
import sys

from . import db

TABLES = ["profile", "experience", "achievements", "education", "skills", "certifications",
          "source_documents", "preferences", "jobs", "events", "documents", "activity_log"]


def status() -> dict:
    with db.connect() as c:
        counts = {t: c.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in TABLES}
        prof = c.execute("SELECT full_name, email FROM profile WHERE id = 1").fetchone()
    folders = [p.name for p in db.jobs_dir().iterdir()] if db.jobs_dir().exists() else []
    return {"db": str(db.db_path()), "counts": counts,
            "profile_name": prof["full_name"] if prof else None,
            "job_folders": len(folders), "is_empty": not any(counts.values()) and not folders}


def reset() -> None:
    for suffix in ("", "-wal", "-shm"):
        p = db.db_path().with_name(db.db_path().name + suffix)
        if p.exists():
            p.unlink()
    jd = db.jobs_dir()
    if jd.exists():
        for child in jd.iterdir():
            shutil.rmtree(child) if child.is_dir() else child.unlink()
    db.jobs_dir().mkdir(parents=True, exist_ok=True)
    with db.connect():
        pass  # recreate empty schema


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "status"
    if cmd == "status":
        s = status()
        print(f"Database: {s['db']}")
        print(f"Profile name: {s['profile_name'] or '(none)'}")
        for t, n in s["counts"].items():
            print(f"  {t:17} {n}")
        print(f"Job folders: {s['job_folders']}")
        print("CLEAN: no data" if s["is_empty"] else "HAS DATA")
        return 0
    if cmd == "reset":
        if "--yes" not in argv:
            print("This deletes ALL JobFinder data (profile, jobs, resumes). "
                  "Re-run with --yes to confirm.")
            return 1
        reset()
        print("Reset complete: database and job folders are empty.")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
