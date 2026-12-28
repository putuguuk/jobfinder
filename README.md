# JobFinder

Your personal job search assistant. Claude finds jobs, writes a resume tailored to each
one (checked for accuracy against your real experience), and keeps track of deadlines
and interviews. You can see it all on a simple dashboard.

## Every day
- **Open Claude.bat**: chat with your assistant. This also opens the dashboard.
- **Start JobFinder.bat**: opens just the dashboard (http://127.0.0.1:8765).

## Things you can say to Claude
- "Here's my resume, please set up my profile." (put the file in the `inbox` folder first)
- "Find me 10 jobs." / "Look for more office manager jobs near Worcester."
- "Here are some jobs I found:" followed by your links
- "What should I do today?" / "What's coming up this week?"
- "I applied to Acme." / "I have an interview with Acme Tuesday at 2pm on Zoom."
- "Acme's deadline is January 30th." / "I'm not interested in the Globex job."
- "I forgot to mention I'm CPR certified."

## The dashboard
- **Ready to apply**: each job has an **Apply** button (it opens the application page,
  or an email that's already addressed), your tailored **Resume**, and **Mark as applied**.
- **Deadlines** are color coded: green = more than a week, amber = within 7 days,
  red = within 2 days, grey = passed.
- **Coming up** shows your interviews and calls.
- You can change anything (dates, notes, status, your profile) on the Jobs and
  My Profile pages.

## First-time setup
Open Claude in this folder and say **"Please do the setup in HANDOFF.md."** It walks
through everything with you.

## For developers
- `jobfinder/db.py`: SQLite data layer (shared). `jobfinder/mcp_server.py`: MCP tools
  the agents use. `jobfinder/web/`: FastAPI dashboard. `jobfinder/docx_render.py`:
  resume .docx output.
- Agents: `.claude/agents/`. Workflows: `.claude/skills/`. Orchestrator rules:
  `CLAUDE.md`.
- Tests: `.venv\Scripts\python.exe -m pytest -q` (tests use a temporary database, never the real one)
- Data check / wipe: `.venv\Scripts\python.exe -m jobfinder.admin status` and `... reset --yes`
- Packaging for the end user: see HANDOFF.md step 0 for what to leave out.
