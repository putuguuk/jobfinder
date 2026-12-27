---
name: update-status
description: Record what happened with an application from the user's own words: applied, interview or call scheduled, deadline changed, rejected, offer, not interested. Use whenever she reports progress on a job.
---

# Update a job from her words

1. **Identify the job.** Use `list_jobs(search="<company>")`. If more than one matches,
   ask which one, briefly ("The Acme Office Manager or the Acme Receptionist job?"). If
   none matches, offer to add it.
2. **Resolve dates and times** against today's date ("next Tuesday at 2" becomes an exact
   YYYY-MM-DDTHH:MM). If the time or date is unclear, ask.
3. **Apply the change:**
   | She says | Do |
   |---|---|
   | applied / sent it | `set_status(id, "applied")` |
   | interview / phone screen / call booked | `add_event(type=…, starts_at, job_id, location=<address or video link>, notes=<who, prep>)` and `set_status(id, "interviewing")` |
   | follow up on <date> | `add_event(type="follow_up", …)` |
   | deadline is <date> | `update_job(id, {"application_deadline": "YYYY-MM-DD"})` |
   | rejected / didn't get it | `set_status(id, "rejected")`, with a kind word |
   | offer! | `set_status(id, "offer")`, and celebrate |
   | not interested | `set_status(id, "withdrawn")` |
4. **Confirm in words**: "Got it: interview with Acme on Tuesday, Jan 13 at 2:00 PM (Zoom).
   It's on your dashboard."
5. **Optional extras** (offer them, don't just do them):
   - If the Google Calendar connector is connected: "Want me to add it to your Google
     Calendar?" Then save the returned id with `update_event`.
   - For interviews: "Want a quick prep sheet for this interview?" (Use the job's
     posting.md and her profile; save it in the job folder as `interview_prep.md`.)
