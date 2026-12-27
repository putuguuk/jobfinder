---
name: find-jobs
description: Search the web for new job postings that match the user's profile and preferences, add them as leads, then run the resume pipeline on the best ones. Use for "find me jobs", "look for more jobs", "any new openings?".
---

# Find jobs, then feed the pipeline

1. **Preconditions.** If `get_profile` is empty, run import-resume first. If
   `get_preferences` has no target titles or location, ask her for them (one short
   question) and save them.
2. **How many?** Default to 15 leads unless she said otherwise.
3. **Search in parallel.** Launch 2–3 `job-searcher` agents at once, each with a
   different slice, for example:
   - Searcher A: titles 1–2 in her main location, plus remote.
   - Searcher B: the other titles and related titles, or nearby towns.
   - Searcher C (optional): employer career sites and ATS boards (Greenhouse, Lever,
     Workday) for her keywords or industries.
   Tell each one how many leads to find and to call add_job as it goes. Leads show up on
   her dashboard right away.
4. **Report** in 2–3 lines: how many were found, the top few by fit and deadline, and how
   many still need apply info.
5. **Confirm and run the pipeline.** "Should I write tailored resumes for the top N?"
   Then follow the batch pipeline in CLAUDE.md, using `get_pipeline_queue` for the order
   and up to 4 jobs in flight at once.
6. When the pipeline is finished, give a short wrap-up: ready to apply (with soonest
   deadlines first), anything that needs her, and what's still waiting.
