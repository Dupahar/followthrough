"""Read-only operations other AI agents can call.

Everything here is computed from Followthrough's published rules or from a
fixed synthetic dataset. Nothing reads the database, so there is no personal
data to leak and nothing an agent can change.
"""

from __future__ import annotations

from typing import Any

from followthrough import messages
from followthrough.triage import OLDER_AGE_YEARS, PersonFactors, ThresholdRule, TriageError, triage
from followthrough.workflow import DEFAULT_DEADLINE_HOURS, OWNER_ROLE, TRANSITIONS, CaseState

# A made-up district, in the shape of the product's dashboard. Not real data.
SYNTHETIC_DISTRICT = {
    "district": "Demo District (synthetic)",
    "period": "last 90 days",
    "sites": [
        {
            "site": "Demo Diagnostic Centre",
            "screened": 1840,
            "flagged": 312,
            "referred": 268,
            "sample_collected": 231,
            "confirmed": 61,
            "treatment_started": 57,
            "lost": 19,
            "overdue_now": 7,
        },
        {
            "site": "Riverside Clinic",
            "screened": 960,
            "flagged": 141,
            "referred": 117,
            "sample_collected": 84,
            "confirmed": 22,
            "treatment_started": 17,
            "lost": 21,
            "overdue_now": 12,
        },
        {
            "site": "Hill Road Health Post",
            "screened": 420,
            "flagged": 77,
            "referred": 70,
            "sample_collected": 66,
            "confirmed": 15,
            "treatment_started": 15,
            "lost": 3,
            "overdue_now": 1,
        },
    ],
}
STEPS = ("flagged", "referred", "sample_collected", "confirmed", "treatment_started")


class ToolError(ValueError):
    """The arguments were wrong; the message is safe to show the calling agent."""


def explain_triage(
    *,
    score: float,
    base_threshold: float,
    age_years: int | None = None,
    prior_tb: bool = False,
    age_60_plus_threshold: float | None = None,
    prior_tb_threshold: float | None = None,
    view: str = "PA",
    image_quality_ok: bool = True,
) -> dict[str, Any]:
    """What Followthrough would do with an AI reader's score, and why."""
    try:
        rule = ThresholdRule(base_threshold, age_60_plus_threshold, prior_tb_threshold)
        decision = triage(
            score=score, quality_ok=image_quality_ok, view=view, rule=rule, factors=PersonFactors(age_years, prior_tb)
        )
    except TriageError as exc:
        raise ToolError(str(exc)) from None
    state = decision.state
    if state is CaseState.REJECTED_QUALITY:
        why = "The image failed the quality check, so no score is trusted. The radiographer is asked for a re-take."
    else:
        rules = " and ".join(r.replace("_", " ") for r in decision.rules)
        compare = "at or above" if state is CaseState.FLAGGED else "below"
        why = f"The score {score} is {compare} the threshold {decision.threshold} (from the {rules} rule). "
        why += (
            "The case is flagged and waits for a doctor's own read; the AI result stays hidden until the doctor opens it."
            if state is CaseState.FLAGGED
            else "No follow-up is opened; the screening is recorded as routine."
        )
    if len(decision.rules) and decision.rules != ("base",):
        why += f" A lower threshold applies because AI readers are known to miss more disease in people aged {OLDER_AGE_YEARS}+ and people treated before."
    return {
        "outcome": state.value,
        "threshold_used": decision.threshold,
        "rules_applied": list(decision.rules),
        "warnings": list(decision.warnings),
        "explanation": why,
        "next_owner": OWNER_ROLE[state].value if state in OWNER_ROLE else None,
        "deadline_hours": DEFAULT_DEADLINE_HOURS.get(state),
        "note": "Decision support only. Thresholds are set per site and per AI reader from local validation data.",
    }


def describe_workflow() -> dict[str, Any]:
    """Every step a case can be in: who owns it, the default deadline, and what can happen next."""
    steps = []
    for state in CaseState:
        actions = [
            {"action": action.value, "leads_to": t.to.value, "outcome": t.outcome.value if t.outcome else None}
            for (s, action), t in TRANSITIONS.items()
            if s is state
        ]
        if state is CaseState.LOST:
            actions.append({"action": "reopen", "leads_to": "the step it was lost from", "outcome": None})
        steps.append(
            {
                "step": state.value,
                "owner": OWNER_ROLE[state].value if state in OWNER_ROLE else None,
                "deadline_hours": DEFAULT_DEADLINE_HOURS.get(state),
                "actions": actions,
            }
        )
    return {
        "steps": steps,
        "escalation": "A missed deadline goes to the owner's supervisor with a new deadline; a second miss marks the case lost and hands it to the programme officer, who can reopen it where it stopped.",
        "note": "Deadlines are placeholders until agreed with a TB programme.",
    }


def follow_through_summary(site: str | None = None) -> dict[str, Any]:
    """How many flagged people reached each step, for a synthetic district (or one of its sites)."""
    sites = SYNTHETIC_DISTRICT["sites"]
    if site:
        sites = [s for s in sites if s["site"].lower() == site.strip().lower()]
        if not sites:
            names = ", ".join(s["site"] for s in SYNTHETIC_DISTRICT["sites"])
            raise ToolError(f"unknown site; choose one of: {names}")
    total = {k: sum(s[k] for s in sites) for k in ("screened", *STEPS, "lost", "overdue_now")}
    flagged = total["flagged"] or 1
    funnel = [
        {"step": step, "people": total[step], "share_of_flagged": round(total[step] / flagged, 3)} for step in STEPS
    ]
    drops = [
        (STEPS[i], STEPS[i + 1], total[STEPS[i]] - total[STEPS[i + 1]])
        for i in range(len(STEPS) - 1)
        if STEPS[i + 1] != "confirmed"
    ]
    worst = max(drops, key=lambda d: d[2])
    return {
        "scope": sites[0]["site"] if site else SYNTHETIC_DISTRICT["district"],
        "period": SYNTHETIC_DISTRICT["period"],
        "screened": total["screened"],
        "funnel": funnel,
        "lost": total["lost"],
        "past_deadline_now": total["overdue_now"],
        "largest_drop": {"from": worst[0], "to": worst[1], "people": worst[2]},
        "by_site": [
            {
                "site": s["site"],
                "flagged": s["flagged"],
                "treatment_started": s["treatment_started"],
                "lost": s["lost"],
                "overdue_now": s["overdue_now"],
            }
            for s in sites
        ],
        "data": "SYNTHETIC. Made-up numbers in the shape of the product's dashboard; not real patients or places.",
    }


def check_message(text: str) -> dict[str, Any]:
    """Would this message to a patient reveal health information to someone reading their phone?"""
    if not text.strip():
        raise ToolError("text must not be empty")
    if len(text) > 2000:
        raise ToolError("text is too long (2,000 characters at most)")
    found = sorted(set(messages.forbidden_terms_in(text)))
    return {
        "safe_to_send": not found,
        "revealing_terms": found,
        "advice": "Safe: it names no disease, test, body part or result."
        if not found
        else "Rewrite without these terms. Say only that a follow-up appointment is due, where and when, and a number to call.",
        "example": messages.TEMPLATES["reminder_en"],
    }


TOOLS: list[dict[str, Any]] = [
    {
        "name": "explain_triage",
        "title": "Explain a triage decision",
        "description": "Given an AI chest X-ray reader's score and a site's thresholds, say whether Followthrough would flag the person for follow-up, which threshold applied and why, who owns the next step and its deadline. Pure rules; no patient data.",
        "function": explain_triage,
        "inputSchema": {
            "type": "object",
            "properties": {
                "score": {
                    "type": "number",
                    "minimum": 0,
                    "maximum": 1,
                    "description": "The AI reader's score, 0 to 1.",
                },
                "base_threshold": {
                    "type": "number",
                    "minimum": 0,
                    "maximum": 1,
                    "description": "The site's threshold for this reader.",
                },
                "age_years": {"type": "integer", "minimum": 0, "maximum": 130},
                "prior_tb": {"type": "boolean", "description": "Previously treated for TB."},
                "age_60_plus_threshold": {"type": "number", "minimum": 0, "maximum": 1},
                "prior_tb_threshold": {"type": "number", "minimum": 0, "maximum": 1},
                "view": {"type": "string", "enum": ["PA", "AP", "LATERAL"]},
                "image_quality_ok": {"type": "boolean"},
            },
            "required": ["score", "base_threshold"],
            "additionalProperties": False,
        },
    },
    {
        "name": "describe_workflow",
        "title": "Describe the follow-up workflow",
        "description": "The steps a flagged person's case goes through, who owns each step, the default deadline, the actions available and what happens when a deadline is missed.",
        "function": describe_workflow,
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "follow_through_summary",
        "title": "Summarise follow-through (synthetic data)",
        "description": "How many flagged people reached each step from flag to treatment, where the largest drop is, and how many are lost or past deadline, for a SYNTHETIC demo district or one of its sites.",
        "function": follow_through_summary,
        "inputSchema": {
            "type": "object",
            "properties": {
                "site": {"type": "string", "description": "Optional site name; omit for the whole district."}
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "check_message",
        "title": "Check a patient message for stigma safety",
        "description": "Checks whether a text message to a patient would reveal health information (disease, test, body part or result, in English or Hindi) to anyone who reads their phone.",
        "function": check_message,
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string", "maxLength": 2000}},
            "required": ["text"],
            "additionalProperties": False,
        },
    },
]
