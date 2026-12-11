"""Write frontend/agent-data.json: the rules the public agent page runs on.

    python tools/build_agent_data.py          # rewrite the file
    python tools/build_agent_data.py --check  # fail if the file is out of date

The page works entirely in the browser, so it needs the triage constants,
the workflow table, the forbidden terms and the synthetic district as data.
Generating them from the Python source keeps the page and the product in
step; a test runs --check.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "integrations" / "agent-api"))

import tools as agent_tools  # noqa: E402
from followthrough import messages, triage  # noqa: E402

OUT = ROOT / "frontend" / "agent-data.json"


def build() -> dict:
    return {
        "generated_from": "src/followthrough (triage, workflow, messages) and integrations/agent-api/tools.py",
        "older_age_years": triage.OLDER_AGE_YEARS,
        "paediatric_age_years": triage.PAEDIATRIC_AGE_YEARS,
        "workflow": agent_tools.describe_workflow(),
        "forbidden_words": list(messages._FORBIDDEN_WORDS),
        "forbidden_devanagari": list(messages._FORBIDDEN_DEVANAGARI),
        "safe_example": messages.TEMPLATES["reminder_en"],
        "district": agent_tools.SYNTHETIC_DISTRICT,
        "steps": list(agent_tools.STEPS),
        "tools": [{k: t[k] for k in ("name", "title", "description", "inputSchema")} for t in agent_tools.TOOLS],
    }


def main() -> int:
    text = json.dumps(build(), ensure_ascii=False, indent=1) + "\n"
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
            print("frontend/agent-data.json is out of date: run python tools/build_agent_data.py")
            return 1
        return 0
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
