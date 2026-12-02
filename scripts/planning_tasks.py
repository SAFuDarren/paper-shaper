"""Select the principle excerpts needed for one planning decision."""

from pathlib import Path
import re


TASKS = {
    "venue": ("venue",),
    "contribution": ("contribution",),
    "narrative": ("argument", "narrative"),
    "results": ("argument", "results"),
    "strengthening": ("strengthening",),
    "writing": ("frontmatter", "exposition", "notation"),
    "figures": ("figures", "results"),
    "rebuttal": ("rebuttal",),
}
CONTRIBUTIONS = ("theory", "empirical", "causal", "tool", "benchmark", "negative")
PRINCIPLE = re.compile(r"^<!-- principle: ([a-z]+) -->\n(.*?)^<!-- /principle -->$", re.M | re.S)


def packet(references, task, goal, contributions):
    goal = goal.strip()
    if not 1 <= len(goal) <= 1000:
        raise ValueError("a planning task needs a goal of 1..1000 characters")

    paths = [references] if isinstance(references, (str, Path)) else list(references)
    contributions = list(dict.fromkeys(contributions))
    by_id = {}
    for reference in paths:
        document = Path(reference).read_text(encoding="utf-8")
        blocks = PRINCIPLE.findall(document)
        if len(blocks) != document.count("<!-- principle:"):
            raise ValueError("invalid planning principle sections; restore reference markdown")
        for key, body in blocks:
            if key in by_id:
                raise ValueError("duplicate planning principle section: " + key)
            by_id[key] = body
    selected = (*TASKS[task], *contributions)
    if any(not by_id.get(key, "").strip() for key in selected):
        raise ValueError("missing required planning principle sections; restore reference markdown")

    return {"scope": "single_task", "task": task, "goal": goal, "contributions": contributions,
            "principles": [{"id": key, "text": by_id[key].strip()} for key in selected]}
