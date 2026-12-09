"""Map a workflow route to the next commands an agent can run as-is (#76).

Each step is ``{"command": [...], "why": str, "needs": [...], "placeholders": [...]}``.
``command`` starts with the running interpreter and this skill's ``framework.py`` so it
can be executed directly. Only values the author must supply appear as placeholders,
and every placeholder is listed in ``placeholders``.
"""

from pathlib import Path
import re
import sys

import prepare
import decision_cards

SCRIPT = Path(__file__).resolve().with_name("framework.py")

MESSAGE_REF = "<author message reference>"
QUOTE = "<author's exact words>"
REASON = "<reason in the author's words>"
RESULT = "<result JSON>"
FOCUS = "<option IDs the author chose>"
PLACEHOLDER = re.compile(r"<[^<>]+>")

START_STATUSES = {"not_started", "stale", "revision_requested"}


def command(*args):
    return [sys.executable, str(SCRIPT), *(str(a) for a in args)]


def step(args, why, needs=()):
    argv = command(*args)
    return {"command": argv, "why": why, "needs": list(needs),
            "placeholders": [a for a in argv if PLACEHOLDER.search(a)]}


def needs_selection(choices):
    """True when the author must name an option for at least one decision."""
    return any(is_focus(c) or (len(c.get("options") or []) > 1 and not decision_cards.is_card(c)) for c in choices or [])


def is_focus(choice):
    return choice.get("id", "").rpartition(".")[2] == "value_focus"


def review_steps(work, route):
    did = route.get("delivery_id", "<delivery ID>")
    choices = route.get("choices") or []
    approve = ["review", work, "--delivery-id", did, "--decision", "approve",
               "--message-ref", MESSAGE_REF, "--quote", QUOTE]
    needs = ["the author's reply to this exact delivery"]
    for choice in choices:
        if is_focus(choice):
            approve += ["--focus", FOCUS]
        elif len(choice.get("options") or []) > 1 and not decision_cards.is_card(choice):
            approve += ["--select", f"{choice['id']}=<option the author chose>"]
    if needs_selection(choices):
        needs.append("the option the author chose for each listed decision")
    if any(decision_cards.is_card(c) for c in choices):
        needs.append("the author's answer to each decision card: add --select CARD=OPTION only where it differs "
                     "from the recommendation")
    members = (route.get("checkpoint") or {}).get("members") or []
    steps = [
        step(["render", work], "Show the author the decision view for this delivery."),
        step(approve, "Record the author's approval and chosen options.", needs),
        step(["review", work, "--delivery-id", did, "--decision", "revise",
              "--message-ref", MESSAGE_REF, "--quote", QUOTE],
             "Record a revision request when the author asks for changes instead"
             + (" (add --node to name the delivery to redo)." if len(members) > 1 else "."), needs[:1]),
    ]
    if members and all(m.startswith("R06:") for m in members):
        steps.insert(2, step(approve + ["--authorize-writing"],
                             "Approve the section plans and record writing permission from the same reply.",
                             needs + ["the author's explicit permission to write"]))
    return steps


def for_route(work, route):
    """Return ordered next steps for a ``route()`` result; empty when the workflow is done."""
    work = str(work)
    if route.get("record_check") == "FAIL":
        return [step(["doctor", work], "Records failed validation; diagnose before changing anything.")]
    action = route.get("action")
    current = route.get("current")
    if action == "work_current_node":
        if route.get("status") in START_STATUSES:
            return [step(["start", work, "--prepare"],
                         f"Start {current}, receive its task packet and a prepared draft folder.")]
        drafted = Path(work) / prepare.result_path(current)
        if not drafted.is_file():
            return [step(["start", work, "--prepare"],
                         "Write the draft folder for the current task; existing files are kept.")]
        result = str(drafted)
        fill = ["every file and field listed in to_fill (rerun start --prepare to list them again)"]
        return [
            step(["validate", work, "--result", result], "Check the prepared delivery without changing state.", fill),
            step(["submit", work, "--result", result, "--render"],
                 "Self-check, freeze the delivery and get the author view in one call.",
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


def for_validation(work, result, result_path=None):
    """Next steps after a read-only preflight of RESULT_PATH."""
    work = str(work)
    path = str(result_path) if result_path else RESULT
    if result.get("ready_to_submit"):
        return [step(["submit", work, "--result", path, "--render"],
                     "The candidate delivery passed preflight; self-check, freeze it and get the author view.")]
    return [step(["validate", work, "--result", path], "Fix the listed errors, then validate again.",
                 ["corrections for every listed error"])]
