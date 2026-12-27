---
name: process-leads
description: Take a list of job leads the user already has (pasted links, pasted job text, a CSV/Word/text file in inbox/, or a Google Sheet) and add them all to the system, then run the resume pipeline. Use for "here are some jobs", "process my leads", "add these".
---

# Process a list of leads

1. **Collect the leads.** Links or text in her message; files in `inbox/` (use
   `extract_document_text` or Read for CSV); a Google Sheet through the Sheets connector
   if it's connected. Count them and say "Got 12 leads, adding them now."
2. **Ingest in parallel.** Split the leads into slices of about 5–8 and launch one
   `job-searcher` per slice, all in one message (mode A, ingest given leads). Each lead
   lands on her dashboard as soon as it's added, and duplicates are skipped
   automatically.
3. **Report**: added, duplicates, and any leads that need apply info or couldn't be
   read.
4. **Run the batch pipeline** from CLAUDE.md on the new leads (unless she said "just add
   them"). Keep up to 4 jobs in flight and move each one forward the moment its step
   finishes, so the first resumes become **Ready to apply** while the rest are still
   being written.
5. Give her a one-line update per finished job, and a short wrap-up at the end.
