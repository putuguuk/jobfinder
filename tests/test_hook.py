import json
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).parent.parent / ".claude" / "hooks" / "only_the_right_agent.py"


def denied(tool, agent=None, **tool_input):
    call = {"tool_name": tool, "tool_input": tool_input}
    if agent:
        call.update(agent_id="a1", agent_type=agent)
    r = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(call),
                       capture_output=True, text=True, check=True)
    return '"deny"' in r.stdout


@pytest.mark.parametrize("tool,owner", [
    ("save_draft", "resume-writer"), ("save_letter", "cover-letter-writer"),
    ("record_review", "resume-reviewer"), ("record_letter_review", "resume-reviewer"),
    ("record_fact_check", "fact-checker"), ("record_letter_fact_check", "fact-checker")])
def test_only_the_owner_may_call(tool, owner):
    tool = f"mcp__jobfinder__{tool}"
    assert denied(tool)
    assert denied(tool, "general-purpose")
    assert not denied(tool, owner)


def test_other_work_is_untouched():
    assert not denied("mcp__jobfinder__set_status")
    assert not denied("mcp__jobfinder__render_letter")
    assert not denied("Write", file_path=r"C:\Tools\JobFinder\jobs\0001-Acme\interview_prep.md")
    assert not denied("Edit", file_path=r"C:\Tools\JobFinder\.claude\agents\resume-writer.md")
    assert denied("Write", file_path=r"C:\Tools\JobFinder\jobs\0001-Acme\cover_letter_v2.md")
    assert denied("Write", file_path="jobs/0001-Acme/Online form answer.txt")
