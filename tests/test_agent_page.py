"""The public agent page runs the same rules as the product (compared through Node)."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "integrations" / "agent-api"))

import tools as python_tools

CASES = [
    ("explain_triage", {"score": 0.5, "base_threshold": 0.6, "age_years": 64, "age_60_plus_threshold": 0.45}),
    ("explain_triage", {"score": 0.5, "base_threshold": 0.6, "age_years": 30}),
    (
        "explain_triage",
        {
            "score": 0.5,
            "base_threshold": 0.6,
            "prior_tb": True,
            "prior_tb_threshold": 0.5,
            "age_years": 70,
            "age_60_plus_threshold": 0.5,
        },
    ),
    ("explain_triage", {"score": 0.9, "base_threshold": 0.6, "image_quality_ok": False}),
    ("explain_triage", {"score": 0.7, "base_threshold": 0.6, "age_years": 9, "view": "AP"}),
    ("describe_workflow", {}),
    ("follow_through_summary", {}),
    ("follow_through_summary", {"site": "riverside clinic"}),
    ("check_message", {"text": "Please visit Room 4 on Monday for your follow-up appointment."}),
    ("check_message", {"text": "Your TB test result is ready. आपकी टीबी रिपोर्ट। Positive!"}),
    ("check_message", {"text": "Tablets are fine but the X-RAY is not; scanning ok"}),
]
ERRORS = [
    ("explain_triage", {"score": 1.5, "base_threshold": 0.6}),
    ("follow_through_summary", {"site": "Nowhere"}),
    ("check_message", {"text": "   "}),
]


def test_agent_data_file_is_generated_from_the_python_source():
    check = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "build_agent_data.py"), "--check"], capture_output=True, text=True
    )
    assert check.returncode == 0, check.stdout


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js")
def test_browser_tools_match_python_exactly():
    script = """
    const T = require('./frontend/agent-tools.js');
    const tools = T.make(require('./frontend/agent-data.json'));
    const out = JSON.parse(process.argv[1]).map(([name, args]) => {
      try { return { ok: tools.call(name, args) }; }
      catch (e) { return { error: e instanceof T.ToolError ? e.message : 'CRASH ' + e }; }
    });
    console.log(JSON.stringify(out));
    """
    run = subprocess.run(
        ["node", "-e", script, json.dumps(CASES + ERRORS)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    results = json.loads(run.stdout)
    by_name = {t["name"]: t["function"] for t in python_tools.TOOLS}
    for (name, args), got in zip(CASES, results, strict=False):
        assert got == {"ok": by_name[name](**args)}, (name, args)
    for (name, args), got in zip(ERRORS, results[len(CASES) :], strict=True):
        with pytest.raises(python_tools.ToolError) as expected:
            by_name[name](**args)
        assert got == {"error": str(expected.value)}, (name, args)
