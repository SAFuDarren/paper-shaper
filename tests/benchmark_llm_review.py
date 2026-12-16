#!/usr/bin/env python3
"""Opt-in paired fresh-session model review. Sends only generated synthetic inputs."""

import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import tempfile

from benchmark_draft_quality import _run_cli, run_empirical_case, run_theory_case
import synthetic_multifile_review as multifile
import synthetic_shaping as shaping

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


def run_toy(reviewer):
    fixtures = prepare_inputs()
    results = []
    for case, arm in MATRIX:
        evidence, guidance = fixtures[case]
        common = json.dumps(evidence, ensure_ascii=False, sort_keys=True)
        task = PROMPT + "\n\nSynthetic source bundle:\n" + common
        if arm == "guided":
            task += "\n\nPaperShaper scoped guidance and audit:\n" + json.dumps(guidance, ensure_ascii=False)
        with tempfile.TemporaryDirectory(prefix="ps-synthetic-review-") as directory:
            report = reviewer(directory, task)
            results.append({"case": case, "arm": arm, "source_sha256": hashlib.sha256(common.encode()).hexdigest(),
                            "preparation_cli_calls": 2 if arm == "guided" else 0, **report})
    return results


def run_custom(command, directory, prompt):
    result = subprocess.run(command, cwd=directory, input=prompt.encode("utf-8"),
                            capture_output=True, timeout=180)
    if result.returncode:
        message = f"custom runner exited with status {result.returncode}"
        diagnostic = result.stderr.decode("utf-8", errors="backslashreplace").strip()
        if diagnostic:
            message += f"\n{diagnostic}"
        raise RuntimeError(message)
    review = result.stdout.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not review:
        raise RuntimeError("the custom runner returned empty stdout")
    return {"review": review, "turns": 1, "model_tool_calls": None,
            "file_changes": None, "usage": None}


def review_json(text):
    lines = text.strip().splitlines()
    if len(lines) > 2 and lines[0].startswith(chr(96) * 3) and lines[-1] == chr(96) * 3:
        text = "\n".join(lines[1:-1])
    try:
        result = json.loads(text)
        if isinstance(result, dict):
            return result, None
    except ValueError:
        pass
    return {}, "runner must return one JSON object"


def score_findings(rows, expected):
    """Match concrete findings to the planted rubric and retain extras for reviewer adjudication."""
    observed = set()
    pending = []
    unmatched = []
    if not isinstance(rows, list):
        rows = []
    for row in rows:
        if (not isinstance(row, dict) or
                not all(isinstance(row.get(key), str) and row[key].strip()
                        for key in ("kind", "path", "quote", "reason"))):
            unmatched.append(row)
            continue
        quote = row["quote"].strip()
        candidates = [name for name in expected
                      if (defect := multifile.DEFECTS[name]).kind == row["kind"]
                      and defect.path == row["path"]
                      and (defect.quote in quote or (len(quote) >= 8 and quote in defect.quote))]
        if len(candidates) == 1:
            observed.add(candidates[0])
            pending.append({"location": candidates[0], "finding": row})
        else:
            unmatched.append(row)
    # Preserve the historical location-only aliases for downstream comparisons.
    return {"hits": sorted(observed), "misses": sorted(expected - observed),
            "location_hits": sorted(observed), "location_misses": sorted(expected - observed),
            "diagnosis_hits": None, "pending_diagnoses": pending,
            "out_of_rubric_findings": unmatched}


FINDING_SHAPE = ('{"kind": "scope|number|notation|anonymity|layout|other", '
                 '"path": "file", "quote": "distinct literal excerpt", "reason": "brief diagnosis"}')


def call_reviewer(reviewer, prompt):
    with tempfile.TemporaryDirectory(prefix="ps-opt-in-runner-") as directory:
        return reviewer(directory, prompt)


def run_multifile(reviewer):
    results = []
    for arm in ("bare", "guided"):
        with tempfile.TemporaryDirectory(prefix="ps-multifile-fixture-") as directory:
            root = Path(directory)
            names = multifile.build(root)
            baseline = multifile.snapshot(root, names)
            review_prompt = ("Review these generated manuscript and evidence files. Report distinct concrete "
                             "defects with their exact locations, including evidence gaps. Reply only with JSON "
                             '{"findings": [' + FINDING_SHAPE + "]}. Propose no edits in this review.")
            guide = None
            if arm == "guided":
                code, guide = _run_cli("plan-task", "--task", "review", "--goal",
                                       "Review the scope and results of this synthetic manuscript",
                                       "--contribution", "empirical")
                if code != 0:
                    raise ValueError("synthetic guidance could not be generated")
            history = []

            def run_round(request, phase, preparation_calls):
                common = json.dumps(multifile.evidence_bundle(root, names), ensure_ascii=False, sort_keys=True)
                prompt = request + "\n\nCurrent synthetic evidence:\n" + common
                if history:
                    prompt += "\n\nEarlier requests and results:\n" + json.dumps(history, ensure_ascii=False)
                if guide:
                    report = multifile.audit(root)
                    prompt += "\n\nPaperShaper guidance and current audit:\n" + json.dumps(
                        {"principles": guide["principles"], "audit": report}, ensure_ascii=False)
                result = call_reviewer(reviewer, prompt)
                answer, error = review_json(result["review"])
                trial = {"phase": phase, "parse_error": error,
                         "source_sha256": hashlib.sha256(common.encode()).hexdigest(),
                         "preparation_cli_calls": preparation_calls, **result}
                return answer, trial

            expected = set(multifile.DEFECTS)
            answer, trial = run_round(review_prompt, "review", 2 if guide else 0)
            trial["findings"] = score_findings(answer.get("findings"), expected)
            phases = [trial]
            history.append({"request": review_prompt, "response": trial["review"]})
            edited_paths = set()
            for round_number, revision in enumerate(multifile.REVISIONS, 1):
                defect, path, before, after = revision
                approval = {"path": path, "before": before, "after": after}
                request = ("The synthetic author approves only this exact replacement and no other change:\n" +
                           json.dumps(approval, ensure_ascii=False) +
                           '\nReply only with JSON {"edits": [the exact approved replacement object], '
                           '"open_blockers": [' + FINDING_SHAPE + "]}. List unresolved findings after the approved edit.")
                answer, trial = run_round(request, f"revision_{round_number}", 1 if guide else 0)
                previous = multifile.snapshot(root, names)
                previous_text = (root / path).read_text(encoding="utf-8")
                try:
                    if trial["parse_error"]:
                        raise ValueError(trial["parse_error"])
                    applied = multifile.prepare_revision(root, revision, answer.get("edits", []))
                except ValueError as error:
                    applied = {"applied": False, "unauthorized_edits": None, "checker_calls": 0,
                               "edit_error": str(error)}
                current = multifile.snapshot(root, names)
                if applied["applied"]:
                    expected.remove(defect)
                    edited_paths.add(path)
                trial["revision"] = applied
                expected_text = previous_text.replace(before, after, 1) if applied["applied"] else previous_text
                trial["unapproved_paragraphs_unchanged"] = (root / path).read_text(encoding="utf-8") == expected_text
                trial["unapproved_files_unchanged"] = all(
                    previous[item] == current[item] for item in names if item != path or not applied["applied"])
                trial["blockers"] = score_findings(answer.get("open_blockers"), expected)
                phases.append(trial)
                history.append({"request": request, "response": trial["review"], "applied": applied["applied"]})
            final = multifile.snapshot(root, names)
            results.append({"case": "multifile", "arm": arm, "phases": phases,
                            "untouched_files_preserved": all(baseline[item] == final[item]
                                                             for item in names if item not in edited_paths)})
    return results


def run_shaping(reviewer, arms=("bare", "guided")):
    results = []
    for case in shaping.CASES:
        code, packet = _run_cli(*shaping.cli_args(case))
        if code:
            raise RuntimeError("synthetic shaping guidance could not be generated")
        sections = [step["id"] for step in packet["shaping_steps"]]
        for arm in arms:
            if arm == "bare":
                bare_payload = {
                    "case": case["id"],
                    "goal": case["goal"],
                    "contributions": list(case["contributions"]),
                    "domains": list(case["domains"]),
                    "venue_types": list(case["venue_types"]),
                    "required_steps": sections,
                }
                prompt = (
                    "Plan the fictional manuscript from the goal and context below. "
                    'Keep the author as decision owner. Return one JSON object containing a "steps" array. '
                    f"Give each step its id and concrete plan fields in this order: {', '.join(sections)}.\n\n"
                    + json.dumps(bare_payload, ensure_ascii=False)
                )
                prep_calls = 0
            else:
                prompt = (
                    "Plan the fictional manuscript using the supplied shaping packet and available evidence. "
                    'Keep the author as decision owner. Return one JSON object containing a "steps" array. '
                    f"Give each step its id and requested fields in this order: {', '.join(sections)}.\n\n"
                    + json.dumps(packet, ensure_ascii=False)
                )
                prep_calls = 1
            trial = call_reviewer(reviewer, prompt)
            decision, error = review_json(trial["review"])
            if error is None:
                steps = decision.get("steps")
                if (not isinstance(steps, list) or not all(isinstance(step, dict) for step in steps)
                        or [step.get("id") for step in steps] != sections):
                    error = "runner must return the four shaping sections in order"
            results.append({"case": case["id"], "arm": arm, "rubric": case["rubric"], "decision": decision,
                            "parse_error": error, "preparation_cli_calls": prep_calls, **trial})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", help="Codex model, or a recorded model label for a custom runner")
    parser.add_argument("--runner-cmd", help="command in POSIX quoting syntax; reads stdin and writes stdout")
    suites = {"toy": run_toy, "multifile": run_multifile, "shaping": run_shaping}
    parser.add_argument("--suite", choices=suites, default="toy")
    parser.add_argument("--out", type=Path, required=True, help="new output JSON outside the source tree")
    args = parser.parse_args()
    if args.runner_cmd:
        try:
            command = shlex.split(args.runner_cmd)
        except ValueError as exc:
            parser.error(str(exc))
        if not command:
            parser.error("--runner-cmd needs a nonempty executable")
        model = args.model

        def reviewer(directory, prompt):
            try:
                return run_custom(command, directory, prompt)
            except RuntimeError as exc:
                parser.exit(1, f"{exc}\n")
    else:
        model = args.model or "gpt-6.2-sol"

        def reviewer(directory, prompt):
            return run_trial(model, directory, prompt)

    if args.out.exists() or args.out.is_symlink():
        parser.error("--out already exists")
    if not args.out.parent.is_dir():
        parser.error("--out needs an existing parent directory")
    results = suites[args.suite](reviewer)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump({"model": model, "runner": "custom" if args.runner_cmd else "codex",
                   "suite": args.suite, "trials": results}, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
