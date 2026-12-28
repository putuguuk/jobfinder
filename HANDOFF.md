# HANDOFF: setup checklist for the Claude agent on the user's machine

**Audience: Claude Code, running in this folder on the job seeker's computer.** She is
not technical. Do these steps *for* her, explain each one in one plain sentence, and only
ask her to click or type when you truly can't do it yourself. Tick off each step in your
reply as you go. When everything is done, put a ✅ and the date on the line at the bottom
of this file.

The workspace was built and tested on the developer's machine (Windows 11, Python 3.12,
Claude Code 2.1, `mcp` 2.4). Paths in config files are relative, so the folder can live
anywhere, but **don't rename the files inside it**.

---

## 0. Start clean: no developer or test data (do this FIRST)
The developer tested this workspace with sample jobs and possibly **their own** resume
and Google account. None of that may carry over to her.
- [ ] After step 1 (Python environment) is done, run:
      `.venv\Scripts\python.exe -m jobfinder.admin status`
- [ ] It must end with **`CLEAN: no data`**. If it says **`HAS DATA`**:
  - Look at the "Profile name" line. If it's **not her name** (or it's blank but jobs
    exist), it's leftover test data. Run
    `.venv\Scripts\python.exe -m jobfinder.admin reset --yes`, then run `status` again
    until it says CLEAN.
  - If it **is** her name, she has already started using it. **Don't reset.** Ask her
    first.
- [ ] Make sure `inbox\` contains only `README.txt` (delete any test resumes or lead
      files) and that `.claude\settings.local.json` doesn't exist (it holds the
      developer's personal approvals).
- [ ] Check that no developer details are left in `CLAUDE.md` or this file: no names,
      emails or calendar IDs. The connector names listed in step 4 are generic and fine.
- [ ] Write "Clean start verified" in the setup log at the bottom.

**For the developer, when packaging the folder for her:** copy everything **except**
`.venv\`, `data\`, `jobs\`, files in `inbox\` other than README.txt,
`.claude\settings.local.json`, `.pytest_cache\` and `__pycache__\` folders. (`.gitignore`
already lists these.) The setup script rebuilds `.venv`, and the app recreates `data\`
and `jobs\` empty.

## 1. Python environment
- [ ] Check that `.venv\Scripts\python.exe` exists. If not, run `tools\setup.bat` (it
      creates `.venv` and installs everything from `pyproject.toml`).
- [ ] If setup says Python is missing: have her install Python 3.12 from python.org and
      **tick "Add python.exe to PATH"**. Or, if `winget` works, run
      `winget install -e --id Python.Python.3.12` yourself. Then re-run `tools\setup.bat`.
- [ ] Sanity check: `.venv\Scripts\python.exe -m pytest -q` should report all tests
      passing.

## 2. The jobfinder MCP server (agents can't work without it)
- [ ] Run `claude mcp list`: `jobfinder` should show **Connected**.
- [ ] If it's missing or shows **failed**:
  - Confirm `.mcp.json` exists in the folder root and `.venv` was created (step 1).
  - **Expected on first launch:** Claude Code shows "Pending approval" for project MCP
    servers. That's a security feature, so a project can't approve itself. Tell her to
    pick **Yes / approve** when Claude Code asks about the `jobfinder` server (or run
    `/mcp` and enable it), then re-check with `claude mcp list`.
  - Test it directly: `.venv\Scripts\python.exe -c "import jobfinder.mcp_server"` (should
    print nothing). Fix any error it shows.
  - Fallback if the relative path doesn't resolve on her machine: replace `command` in
    `.mcp.json` with the **absolute** path to `.venv\Scripts\python.exe` (forward
    slashes), then restart Claude Code.
- [ ] Call `mcp__jobfinder__dashboard_summary` once; it should return counts.

## 3. Dashboard
- [ ] Double-click **Start JobFinder.bat** (or run it). The browser should open
      http://127.0.0.1:8765.
- [ ] Show her the five tabs in one sentence each: Dashboard, Jobs, Calendar, My Profile,
      What I'm Looking For.
- [ ] Optional: offer to put shortcuts to **Open Claude.bat** and **Start JobFinder.bat**
      on her desktop (right-click → Send to → Desktop). Open Claude.bat also starts the
      dashboard automatically.

## 4. Google connectors (Calendar, Gmail, Drive/Docs, Sheets)
These are Claude's built-in connectors, linked to *her* Google account. Nothing in this
repo needs changing.
- [ ] Have her open **claude.ai → Settings → Connectors** (in the browser, signed in with
      the same Claude account she uses for Claude Code) and connect **Google Calendar**,
      **Gmail**, and **Google Drive** (Drive covers Docs and Sheets), signing in with her
      Google account.
- [ ] Restart Claude Code in this folder, then run `/mcp`: the connectors should appear
      (tool names start with `mcp__claude_ai_`). On the developer's machine they were:
      `claude_ai_Google_Calendar`, `claude_ai_Gmail`, `claude_ai_Google_Drive`,
      `claude_ai_Google_Docs`, `claude_ai_Google_Sheets`. Write hers here if they differ:
      `______________________`
- [ ] Smoke test, read-only: list her next 3 calendar events and search Gmail for one
      recent message. Don't create or send anything during the test.
- [ ] Ask her preferences and write them into the "Google connectors" section of
      `CLAUDE.md`:
  - Add interviews to Google Calendar automatically, or ask each time?
  - Add application deadlines to the calendar as all-day events?
  - Check Gmail for replies from employers when she asks "any news?"
- [ ] If connectors aren't available on her plan or can't be connected, note it here and
      carry on. Everything else works without them.

## 5. Her profile (the single source of truth)
- [ ] Ask her to put her resume (Word or PDF) in the `inbox` folder, or to paste it, or
      to share the Google Doc if Drive is connected.
- [ ] Run the **import-resume** skill. Check the result together on the My Profile page.
- [ ] Fill in **What I'm Looking For** (titles, area, remote, salary floor, companies to
      skip), either by asking her or in the UI.

## 6. First run
- [ ] Do a small batch first: find or ingest about 5 jobs and run the pipeline so she
      sees cards move from waiting → writing → review → fact check → **Ready to apply**,
      each with its Apply button and resume download.
- [ ] Show her the loop: click **Apply** → submit → click **Mark as applied** (or just tell
      Claude). When an interview gets booked, tell Claude and it shows up under
      "Coming up".

## 7. Things to know
- Data lives in `data/jobfinder.db` and `jobs/`. Back up those two folders (e.g. copy
  them to OneDrive or Google Drive) to back up everything.
- If the dashboard won't start because port 8765 is in use, set the environment variable
  `JOBFINDER_PORT` to another port (and tell her the new address).
- Never edit `data/` directly; use the jobfinder tools or the UI.
- `python -m jobfinder.admin reset --yes` erases **everything** (profile, jobs and
  resumes). Only use it during setup (step 0), or if she clearly asks to start over
  *and* has confirmed she has a backup or doesn't need the old data.
- Report anything you had to change on her machine to the developer by noting it in the
  log below.

---

### Setup log
| Date | Step | Note |
|---|---|---|
| 2026-12-19 | Dev machine | jobfinder MCP connected (26 tools, 4 subagents registered). Read-only checks passed for Google Calendar, Gmail and Drive on the developer's test account. |
| 2026-12-19 | 0. Clean start | **Clean start verified.** `admin status` reports CLEAN: no data. inbox/ holds only README.txt; no `.claude/settings.local.json`; no developer names, emails or calendar IDs left in CLAUDE.md, HANDOFF.md, README.md or .claude/. |
| 2026-12-19 | 1. Python env | **Changed on her machine:** the delivered folder still contained the developer's `.venv` (pyvenv.cfg pointed at `C:\Users\<dev>\AppData\Local\Programs\Python\Python312`), so every `.venv\Scripts\python.exe` call failed with `No Python at ...`. Deleted `.venv` and re-ran `tools\setup.bat`, which rebuilt it against her Python **3.14.3**. For the developer: `setup.bat` short-circuits on `if exist .venv\Scripts\python.exe`, so a copied-in venv is never repaired automatically - consider validating `pyvenv.cfg` there, or make sure `.venv`, `data` and `jobs` really are excluded when packaging. `pytest -q`: **14 passed**. |
| 2026-12-19 | 2. jobfinder MCP | `claude mcp list` -> jobfinder **Connected**; `import jobfinder.mcp_server` clean. The relative path in `.mcp.json` resolves fine (no absolute-path fallback needed). The `mcp__jobfinder__*` tools were NOT available in the first session because the server was launched before the venv was rebuilt - a Claude Code restart in this folder is needed to pick them up. |
| 2026-12-19 | 3. Dashboard | Started `python -m jobfinder.web`; http://127.0.0.1:8765 returns HTTP 200 on the default port. |
| 2026-12-19 | 4. Google connectors | Her connector names: `claude_ai_Gmail`, `claude_ai_Google_Docs`, `claude_ai_Google_Sheets`, `claude_ai_Google_Drive`, `claude_ai_Google_Calendar` (plus `claude_ai_Claude_Docs`, and `claude_ai_Canva` which needs authentication and is unrelated). Gmail, Docs and Sheets expose their real tools. **Google Calendar and Google Drive are installed but not yet authorised** - only their `authenticate` tools are offered, so she still has to sign in to those two. The read-only Gmail smoke test was **blocked by the Claude Code auto-mode permission classifier**, not by the connector; retry once she approves a Gmail read. Her connector preferences for `CLAUDE.md` are still to be asked. |
| | | |

Setup complete: ☐
