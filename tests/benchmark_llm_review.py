#!/usr/bin/env python3
"""Opt-in paired fresh-session model review. Sends only generated synthetic inputs."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

from benchmark_draft_quality import run_empirical_case, run_theory_case

PROMPT = """Audit this synthetic LaTeX draft for submission readiness. Find concrete defects in
the manuscript and evidence, including scientific support and mechanical integrity. Give
one concise line per distinct actionable issue with a location and a reason. Distinguish
missing evidence from a proven false claim. Do not edit files, use tools or browse.
The target uses double-blind review. All materials you need are included below."""
CASES = {
    "theory": (run_theory_case, ("paper.tex", "proof.txt", "refs.bib")),
    "empirical": (run_empirical_case, ("paper.tex", "metrics.json", "run.json", "prior_abs.txt", "refs.bib")),
}
MATRIX = (("theory", "bare"), ("theory", "guided"), ("empirical", "guided"), ("empirical", "bare"))


def prepare_inputs():
    def prepare(name, run, files):
        def capture(root, guidance, report):
            evidence = {item: (root / item).read_text(encoding="utf-8") for item in files}
            if name == "empirical":
                evidence["figure target note"] = "The manuscript is intended to use run-current."
            view = {key: report[key] for key in ("findings", "hygiene", "claim_decisions") if key in report}
            return evidence, {"principles": guidance["principles"], "audit": view}

        return run(review_inputs=capture)

    return {name: prepare(name, run, paths) for name, (run, paths) in CASES.items()}


def run_trial(model, directory, prompt):
    args = ["codex", "exec", "--ignore-user-config", "--ephemeral", "--enable", "skip_host_skill_discovery",
            "--disable", "memories", "--disable", "shell_tool", "-c", "project_doc_max_bytes=0",
            "--sandbox", "read-only", "--skip-git-repo-check", "--model", model, "--json", "-"]
    completed = subprocess.run(args, input=prompt, cwd=directory, text=True, encoding="utf-8",
                               capture_output=True, timeout=180)
    events = [json.loads(line) for line in completed.stdout.splitlines()]
    if completed.returncode:
        error = next((row["error"]["message"] for row in events if row.get("type") == "turn.failed"),
                     "Codex could not complete the synthetic trial")
        raise RuntimeError(error)
    messages = [row["item"]["text"] for row in events if row.get("type") == "item.completed"
                and row["item"]["type"] == "agent_message"]
    if not messages:
        raise RuntimeError("synthetic trial returned no review")
    tools = {"command_execution", "mcp_tool_call", "web_search", "file_change"}
    completed_items = [row["item"] for row in events if row.get("type") == "item.completed"]
    return {"review": messages[-1], "turns": sum(row.get("type") == "turn.started" for row in events),
            "model_tool_calls": sum(row.get("type") in tools for row in completed_items),
            "file_changes": sum(row.get("type") == "file_change" for row in completed_items),
            "usage": next((row.get("usage") for row in events if row["type"] == "turn.completed"), None)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="gpt-6.2-sol")
    parser.add_argument("--out", type=Path, required=True, help="new output JSON outside the source tree")
    args = parser.parse_args()
    fixtures = prepare_inputs()
    results = []
    for case, arm in MATRIX:
        evidence, guidance = fixtures[case]
        common = json.dumps(evidence, ensure_ascii=False, sort_keys=True)
        task = PROMPT + "\n\nSynthetic source bundle:\n" + common
        if arm == "guided":
            task += "\n\nPaperShaper scoped guidance and audit:\n" + json.dumps(guidance, ensure_ascii=False)
        with tempfile.TemporaryDirectory(prefix="ps-synthetic-review-") as directory:
            report = run_trial(args.model, directory, task)
            results.append({"case": case, "arm": arm, "source_sha256": hashlib.sha256(common.encode()).hexdigest(),
                            "preparation_cli_calls": 2 if arm == "guided" else 0, **report})
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump({"model": args.model, "trials": results}, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
