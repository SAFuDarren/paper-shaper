"""Map a workflow route to the next commands an agent can run as-is (#76).

Each step is ``{"command": [...], "why": str, "needs": [...], "placeholders": [...]}``.
``command`` starts with the running interpreter and this skill's ``framework.py`` so it
can be executed directly. Only values the author must supply appear as placeholders,
and every placeholder is listed in ``placeholders``.
"""

from pathlib import Path
import sys

SCRIPT = Path(__file__).resolve().with_name("framework.py")

MESSAGE_REF = "<author message reference>"
QUOTE = "<author's exact words>"
REASON = "<reason in the author's words>"
RESULT = "<result JSON>"
SELECTION = "<selection JSON>"
PLACEHOLDERS = (MESSAGE_REF, QUOTE, REASON, RESULT, SELECTION)

START_STATUSES = {"not_started", "stale", "revision_requested"}


def command(*args):
    return [sys.executable, str(SCRIPT), *(str(a) for a in args)]


def step(args, why, needs=()):
    argv = command(*args)
    return {"command": argv, "why": why, "needs": list(needs),
            "placeholders": [a for a in argv if a in PLACEHOLDERS]}


def needs_selection(choices):
    """True when the author must name an option for at least one decision."""
    return any(c.get("id") == "value_focus" or len(c.get("options") or []) > 1 for c in choices or [])


def review_steps(work, route):
    did = route.get("delivery_id", "<delivery ID>")
    choices = route.get("choices") or []
    approve = ["review", work, "--delivery-id", did, "--decision", "approve",
               "--message-ref", MESSAGE_REF, "--quote", QUOTE]
    needs = ["the author's reply to this exact delivery"]
    if needs_selection(choices):
        approve += ["--selection-file", SELECTION]
        needs.append("the option the author chose for each listed decision")
    return [
        step(["render", work], "Show the author the decision view for this delivery."),
        step(approve, "Record the author's approval and chosen options.", needs),
        step(["review", work, "--delivery-id", did, "--decision", "revise",
              "--message-ref", MESSAGE_REF, "--quote", QUOTE],
             "Record a revision request when the author asks for changes instead.", needs[:1]),
    ]


def for_route(work, route):
    """Return ordered next steps for a ``route()`` result; empty when the workflow is done."""
    work = str(work)
    if route.get("record_check") == "FAIL":
        return [step(["doctor", work], "Records failed validation; diagnose before changing anything.")]
    action = route.get("action")
    current = route.get("current")
    if action == "work_current_node":
        if route.get("status") in START_STATUSES:
            return [step(["start", work], f"Start {current} and receive its task packet.")]
        return [
            step(["form", work], "Get the result manifest schema for the current task."),
            step(["validate", work, "--result", RESULT], "Check the candidate delivery without changing state.",
                 ["a result JSON listing every required artifact"]),
            step(["submit", work, "--result", RESULT], "Freeze the delivery for author review.",
                 ["a result JSON that passes validate"]),
        ]
    if action == "wait_for_human_review":
        return review_steps(work, route)
    if action == "needs_explicit_unit_writing_authority":
        return [step(["authorize", work, "--unit", "all", "--message-ref", MESSAGE_REF, "--quote", QUOTE],
                     "Writing needs the author's explicit permission for the planned units.",
                     ["the author's explicit permission to write"])]
    if action == "needs_author_value_focus":
        return [step(["reopen", work, "--node", "R02", "--adopt-value-focus", "--reason", REASON],
                     "Mainline planning needs an explicit author value focus.")]
    if action == "reopen_recommended":
        stage = route.get("reopen_stage", "<stage>")
        return [step(["reopen", work, "--node", stage, "--reason", REASON],
                     f"A recorded compression failure points back to {stage}; redo it instead of adding prose.")]
    if action == "planning_complete_stop":
        return [step(["authorize", work, "--unit", "all", "--message-ref", MESSAGE_REF, "--quote", QUOTE],
                     "Planning is complete. Writing starts only if the author grants permission.",
                     ["the author's explicit permission to write"])]
    return []


def for_validation(work, result):
    """Next steps after a read-only preflight."""
    work = str(work)
    if result.get("ready_to_submit"):
        return [step(["submit", work, "--result", RESULT], "The candidate delivery passed preflight; freeze it.")]
    return [step(["validate", work, "--result", RESULT], "Fix the listed errors, then validate again.",
                 ["corrections for every listed error"])]
