"""Select the principle excerpts needed for one planning decision."""

import re


TASKS = {
    "venue": ("venue",),
    "contribution": ("contribution",),
    "narrative": ("argument", "narrative"),
    "results": ("argument", "results"),
    "strengthening": ("strengthening",),
}
CONTRIBUTIONS = ("theory", "empirical", "causal", "tool", "benchmark", "negative")
PRINCIPLE = re.compile(r"^<!-- principle: ([a-z]+) -->\n(.*?)^<!-- /principle -->$", re.M | re.S)


def packet(reference, task, goal, contributions):
    goal = goal.strip()
    if not 1 <= len(goal) <= 1000:
        raise ValueError("a planning task needs a goal of 1..1000 characters")

    contributions = list(dict.fromkeys(contributions))
    document = reference.read_text(encoding="utf-8")
    blocks = PRINCIPLE.findall(document)
    by_id = dict(blocks)
    selected = (*TASKS[task], *contributions)
    if (len(blocks) != len(by_id) or len(blocks) != document.count("<!-- principle:")
            or any(not by_id.get(key, "").strip() for key in selected)):
        raise ValueError("invalid planning principle sections; restore references/evaluation-methods.md")

    return {"scope": "single_task", "task": task, "goal": goal, "contributions": contributions,
            "principles": [{"id": key, "text": by_id[key].strip()} for key in selected]}
