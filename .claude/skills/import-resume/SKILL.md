---
name: import-resume
description: Build or update the user's profile (single source of truth) from her resume or other documents. Use when she says "here's my resume", drops a file in inbox/, pastes resume text, or wants to re-import.
---

# Import her resume into the profile

1. **Find the document.** Check `inbox/` (Glob) for .docx/.pdf/.txt/.md files, or use the
   text she pasted. For a Google Doc, use the Google Drive connector if it's connected;
   otherwise ask her to download it as Word into `inbox/`.
2. **Get the text**: `extract_document_text("inbox/<file>")`.
3. **Store the original**: `save_source_document(name=<filename>, content=<text>)`. The
   fact checker relies on this, so never skip it.
4. **Is there an existing profile?** Call `get_profile`. If it has data, ask her: "Replace
   your profile with this resume, or add anything new to it?" Use replace_all=True only
   for a replace.
5. **Fill in the profile**, copying her facts exactly (no embellishing, no guessing):
   - `update_profile`: full_name, email, phone, location, linkedin, website, headline,
     summary.
   - `upsert_profile_items("experience", [...])`: employer, title, location,
     start_date, end_date ("Present" if current), description, sort_order (0 = most
     recent).
   - `upsert_profile_items("achievements", [...])`: one row per bullet, with
     experience_id from the saved experience rows, `text`, `metrics` (numbers only if
     stated), and `source_quote` = the exact original bullet.
   - education, skills (with a category such as Software / Languages / Licenses /
     Soft skills), certifications.
6. **Show her a short summary** (not a dump), for example: "I've set up your profile: 4
   jobs (most recent: Office Manager at Acme, 2018–now), 2 degrees, 18 skills. You can
   check or edit it on the My Profile page." Then ask 1–3 quick questions about any gaps
   that would make her resumes stronger, such as "Do you know roughly how many people or
   how big a budget you managed at Acme?" Save her answers as achievements, with
   source_quote "Told to assistant on <date>: …".
7. **Preferences.** If `get_preferences` is empty, ask what she's looking for (titles,
   area, remote, salary floor, companies to avoid) and save with `set_preferences`.
8. Suggest the next step: "Want me to start looking for jobs?"
