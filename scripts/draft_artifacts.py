"""Readback of deterministic figure reuse candidates."""

import workflow_state as core
from research_map import keyed, require


def summarize(candidates, review):
    if not candidates and not (review and "figure_reuse_checks" in review):
        return None
    ids = {item["id"] for item in candidates}
    decisions = keyed(review.get("figure_reuse_checks", []), "figure reuse checks") if review else {}
    require(set(decisions) <= ids, "figure reuse check does not match the current included files")
    pending, checked = [], []
    for item in candidates:
        key = item["id"]
        decision = decisions.get(key, {})
        disposition = decision.get("disposition")
        if disposition in (None, "unverified"):
            pending.append(key)
            continue
        require(disposition == "intentional_reuse" and core.nonempty(decision.get("basis")),
                "figure reuse check needs a concrete explanation of intentional reuse")
        checked.append({"id": key, "basis": decision["basis"]})
    return {"candidates": candidates, "checked": checked, "pending": pending}
