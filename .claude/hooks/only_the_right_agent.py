"""PreToolUse hook: writing, reviewing and fact-checking belong to the subagents.

The main session (the orchestrator) must delegate these. Subagent calls carry
agent_id and agent_type; main-session calls carry no agent_id.
"""
import json
import re
import sys

OWNERS = {
    "save_draft": "resume-writer",
    "save_letter": "cover-letter-writer",
    "record_review": "resume-reviewer",
    "record_letter_review": "resume-reviewer",
    "record_fact_check": "fact-checker",
    "record_letter_fact_check": "fact-checker",
}
# Application documents inside jobs/ (posting.md, interview_prep.md etc. are fine).
DOCUMENT = re.compile(r"/jobs/.*/(draft_v|cover[ _]letter|form[ _]answers|online form|resume)[^/]*$",
                      re.IGNORECASE)


def refusal(call: dict) -> str | None:
    tool = call.get("tool_name", "")
    agent = call.get("agent_type") if call.get("agent_id") else None
    if tool.startswith("mcp__jobfinder__"):
        owner = OWNERS.get(tool.removeprefix("mcp__jobfinder__"))
        if owner and agent != owner:
            return (f"Only the {owner} subagent may do this. Delegate it with the Agent tool "
                    f"(subagent_type: {owner}); don't work around this block.")
    elif tool in ("Write", "Edit"):
        path = "/" + str(call.get("tool_input", {}).get("file_path", "")).replace("\\", "/")
        if DOCUMENT.search(path):
            return ("Application documents aren't edited by hand. Send the change to "
                    "resume-writer or cover-letter-writer, then review, fact-check and render.")
    return None


if __name__ == "__main__":
    reason = refusal(json.load(sys.stdin))
    if reason:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": reason}}))
