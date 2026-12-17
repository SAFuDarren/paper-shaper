"""Stateless rehearsal for an explicitly requested first draft. No state or approval writes."""

from pathlib import Path

import claim_integrity
import editorial
import draft_constraints
import draft_results
import draft_artifacts
import draft_reporting
import ladder_scan
import manuscript_audit as ma
import planning_records as records
import planning_tasks
import project_readers
import selfcheck
import venue_conventions
import workflow_state as core
from research_map import keyed, require

REFERENCES = Path(__file__).resolve().parents[1] / "references"


def starter(files, paths):
    sources = []
    for path in dict.fromkeys(paths):
        digest = files.fingerprint(path)
        require(digest is not None, "missing source: " + path)
        sources.append({"path": path, "sha256": digest})
    return {
        "version": "1", "reader": None, "problem": None, "primary": None, "sources": sources,
        "assessment": {k: {"status": None, "basis": None, "next": None}
                       for k in sorted(records.ASSESSMENT_CRITERIA)},
        "claims": [{"id": None, "kind": None, "statement": None, "scope": None, "warrant": None,
                    "challenge": None, "depends_on": [], "comparison": None,
                    "evidence": [{"path": paths[0] if paths else None, "start": 1, "end": 1}]}],
    }


def passages(files, sources, refs, line_cache):
    require(isinstance(refs, list) and refs, "each result needs a source passage")
    result = []
    for ref in refs:
        require(isinstance(ref, dict) and ref.get("path") in sources, "use a pinned evidence path")
        path = ref["path"]
        if path not in line_cache:
            target = files.path(path)
            line_cache[path] = (project_readers.read_lines(target)
                                if target.suffix.lower() in project_readers.STRUCTURED_EXTS
                                else files.read(path).splitlines())
        text = ma.passage(line_cache[path], ref)
        require(text.strip(), "empty source passage")
        result.append({"path": path, "start": ref["start"], "end": ref["end"], "text": text})
    return result


def outline(files, spec):
    require(isinstance(spec, dict) and spec.get("version") == "1", "expected a version 1 brief")
    records.text(spec, "reader problem primary", "brief")
    records.check_assessment(spec.get("assessment"), "brief")
    pins = spec["sources"]
    require(isinstance(pins, list) and pins and all(isinstance(p, dict) for p in pins), "pin sources first")
    sources = set()
    for pin in pins:
        require(pin["path"] not in sources and files.pin(pin)["status"] == "current",
                "evidence missing, duplicated or changed: " + pin["path"])
        sources.add(pin["path"])
    claims = keyed(spec["claims"], "draft claims")
    require(spec["primary"] in claims, "select a primary claim")
    order, seen, line_cache = [], set(), {}
    for key, row in claims.items():
        records.text(row, "kind statement scope warrant challenge", key)
        require(row["kind"] in planning_tasks.CONTRIBUTIONS, key + ": unknown contribution kind")
        deps = row.get("depends_on", [])
        require(isinstance(deps, list) and set(deps) <= seen, key + ": introduce dependencies first")
        step = {"id": key, "kind": row["kind"], "lead": row["statement"], "scope": row["scope"],
                "depends_on": deps, "warrant": row["warrant"], "challenge": row["challenge"],
                "passages": passages(files, sources, row["evidence"], line_cache)}
        if row.get("comparison") is not None:
            step["comparison"] = claim_integrity.protocol(row["comparison"])
        if row.get("selection") is not None:
            step["selection"] = claim_integrity.selection(row["selection"])
        elif row["kind"] in {"empirical", "benchmark"}:
            step["selection"] = {"status": "not_recorded", "next": "Do not infer independent validation."}
        seen.add(key)
        order.append(step)
    return claims, order


def in_body(root, files, entry, location):
    """Check the primary anchor in reading order, including literal inputs before the appendix."""
    started = False
    for chunk in ladder_scan.traverse_latex(root, [entry], files=files):
        source = chunk["source"]
        if chunk["in_appendix_at_start"]:
            break
        cut = ladder_scan.APPENDIX_RE.search(source)
        source = source[:cut.start()] if cut else source
        if not started:
            prefix, begin, source = source.partition(r"\begin{document}")
            if not begin:
                continue
            started = True
            source = "\n" * prefix.count("\n") + source
        source, end, _ = source.partition(r"\end{document}")
        if chunk["path"] == location["path"]:
            if "quote" in location:
                if location["quote"] in source:
                    return True
            elif 0 <= location["label_line"] - chunk["start_line"] < len(source.splitlines()):
                return True
        if end:
            break
    return False


def check_preview(root, files, entry, claims, primary, values, *, kinds, drafting_checks, reporting=()):
    require(Path(entry).suffix.lower() == ".tex", "preview needs a LaTeX entry")
    require(files.fingerprint(entry) is not None, "missing preview")
    hygiene = ma.hygiene(root, [entry], files=files)
    diagnostics = selfcheck.run_checks(root, [entry], files=files, conventions=values, include_ladder=True,
                                       l0_claim=primary["statement"] + " " + primary["scope"])
    report = diagnostics["reader_scan"]
    ladder = report["ladder"]
    locations = {}
    for key, claim in claims.items():
        use = claim.get("use", {"path": entry, "quote": claim["statement"]})
        require(isinstance(use, dict) and use.get("path") in report["checked_tex_files"],
                key + ": locate the result in the delivered manuscript")
        locations[key] = ma.anchor(files, use)
    alerts = [row for row in diagnostics["findings"] if row["check_id"] == "check:l2.scope_shift"]
    missing = [name for name in ("title", "abstract", "sections") if not ladder.get(name)]
    if not in_body(root, files, entry, locations[primary["id"]]):
        missing.append("primary_claim_in_main_text")
    issues = {key: rows for key, rows in hygiene.items() if isinstance(rows, list) and rows
              and not key.startswith("checked_") and key != "figure_reuse_candidates"}
    unchecked_citations = not hygiene["bibliographies_complete"] and any(
        ma.CITE_CMD.search(ma.latex_source(files.read(path))) for path in hygiene["checked_tex_files"])
    needs_work = alerts or missing or issues or unchecked_citations or not diagnostics["passed"]
    checks = planning_tasks.editorial_checks(
        REFERENCES, "readback", kinds, features=editorial.manuscript_features(ladder), compact=True, reporting=reporting)
    # Keep the guidance already selected for this draft and add phase-specific review checks.
    for key, guidance in drafting_checks.items():
        checks.setdefault(key, guidance)
    return {"action": "revise" if needs_work else "read_back",
            "editorial_checks": checks,
            "checked_tex_files": report["checked_tex_files"],
            "figure_reuse_candidates": hygiene["figure_reuse_candidates"],
            "locations": locations, "risks": diagnostics["counts_by_check"],
            "scope_alerts": alerts, "missing": missing, "hygiene": issues,
            "unchecked_citations": unchecked_citations,
            "corrections": diagnostics["findings"][:12], "total_findings": diagnostics["total_findings"],
            "reader": selfcheck.build_retelling_packets(report)["skim_path"],
            "next": "Correct material problems, rerun on changed text, then independently compare the reader's "
                    "retelling with each scope and source. Deliver the draft and unresolved decisions separately. "
                    "Never infer approval or semantic support from these checks."}


def compact(result):
    """Trim only the repeated material. All checks and the review digest use the full inputs."""
    out = {**result, "compact": True}
    if "locations" in out:
        out["order"] = [{k: v for k, v in step.items() if k not in {"passages", "warrant", "challenge"}}
                        for step in result["order"]]
        out["locations"] = {key: {k: v for k, v in ref.items() if k in {"path", "start", "end"}}
                            for key, ref in result["locations"].items()}
        if result["action"] == "deliver_preview":
            for key in ("reader", "editorial_checks"):
                out.pop(key, None)
    return out


def add_result_checks(result, candidates, review):
    pending = draft_results.decisions(candidates, review)
    result["quantitative_results"] = {"candidates": candidates, "pending": pending}
    if pending:
        result.update(action="revise", next="Move each newly supported result into the main results and register "
                      "its source, remove unsupported results, or resolve the listed candidates in the readback.")


def readback(result, digest, claims, record, candidates, report_items):
    """A mechanical receipt for an agent assessment. This does not authorize a delivery."""
    if record is None:
        result["readback_template"] = {
            "version": "1", "review_sha256": digest,
            "readings": {"skim_path": {"problem": None, "claim": None, "evidence": None,
                                       "quoted_passages": [], "matches_l0": None}},
            "judgments": [{"id": key, "support": None, "reason": None} for key in claims],
        }
        if "goal" in result:
            result["readback_template"]["goal_check"] = {"met": None, "basis": None}
        if report_items:
            result["readback_template"]["reporting_checks"] = draft_reporting.template(report_items)
        if result.get("figure_reuse"):
            result["readback_template"]["figure_reuse_checks"] = [
                {"id": row["id"], "disposition": None, "basis": None}
                for row in result["figure_reuse"]["candidates"]]
        if candidates:
            result["readback_template"]["result_checks"] = [
                {"id": row["id"], "disposition": None, "basis": None} for row in candidates]
        add_result_checks(result, candidates, None)
        return result
    if "goal" in result:
        check = record.get("goal_check")
        require(isinstance(check, dict) and type(check.get("met")) is bool and core.nonempty(check.get("basis")),
                "goal_check needs met and a concrete basis for the requested deliverable")
        result["goal_check"] = check
        if not check["met"]:
            result.update(action="revise", next="Reconcile the draft with the original request and repeat the reading.")
    mismatches = selfcheck.retelling_findings(record)
    reading = record["readings"].get("skim_path")
    require(reading, "retell the skim path before delivery")
    reader = result["reader"]
    excerpts = [reader["title"], reader["abstract"], *reader["sections"], *reader["main_theorems"],
                *reader["lead_sentences"], *(d["caption"] for d in reader["displays"])]
    require(all(any(text and quote in text for text in excerpts) for quote in reading["quoted_passages"]),
            "readback quotation absent from skim path")
    judgments = keyed(record.get("judgments"), "claim judgments")
    require(set(judgments) == set(claims), "judge every listed result against its own sources")
    for key, row in judgments.items():
        records.text(row, "reason", key)
        require(row.get("support") in {"supported", "partial", "conflict", "unknown"}, key + ": invalid support")
    add_result_checks(result, candidates, record)
    unresolved = [key for key, row in judgments.items() if row["support"] != "supported"]
    affected = {}
    for key, claim in claims.items():  # outline already verified a topological order
        pending = [dep for dep in claim.get("depends_on", ()) if dep in unresolved or dep in affected]
        if pending:
            affected[key] = pending
    result["recheck_dependencies"] = affected
    if unresolved or mismatches:
        result["action"] = "revise"
        result["next"] = ("Resolve the first disputed step. Recheck dependent results, even if originally "
                          "marked supported. A proof gap alone does not refute the theorem.")
    elif result["action"] == "read_back":
        result.update(action="deliver_preview", next="Deliver the unapproved preview with remaining decisions separately.")
    result.update(unresolved_claims=unresolved, reading_conflicts=mismatches, review_sha256=digest)
    return result


def reporting_context(spec):
    """Resolve optional reporting guidance from the pinned brief."""
    domains = spec.get("domains", [])
    context = spec.get("method_context", "")
    require(isinstance(domains, list) and all(isinstance(x, str) for x in domains), "brief domains must be a list")
    require(isinstance(context, str) and len(context) <= 1000, "method_context must be at most 1000 characters")
    domains = planning_tasks.selected_values(domains, planning_tasks.DOMAINS, "brief domain")
    # Keep method context separate from the user's literal constraints and untrusted source text.
    request = " ".join([spec.get("goal", ""), context])
    return planning_tasks.reporting_topics("writing", "methods" if context else None, domains, request)


def run(root, sources, spec, entry, conventions=None, review=None, *, goal=None):
    require(root.is_dir(), "select an existing project root")
    require(not (root / "workflow-state.json").exists(), "use status to continue this managed workflow")
    require(entry or review is None, "--readback requires --entry")
    files = ma.Files(root)
    if conventions is not None:
        venue_conventions.validate(conventions)
    result = {"mode": "first_draft_preview", "approved": False, "guide": "references/first-draft.md"}
    if spec is None:
        require(not entry, "--entry requires --spec")
        template = starter(files, sources)
        if goal is not None:
            require(core.nonempty(goal), "expected a nonempty goal")
            template["goal"] = goal
            inferred, unverified = draft_constraints.extract(goal)
            if inferred:
                template["abstract_checks"] = inferred
            if unverified:
                result["unverified_abstract_constraints"] = unverified
        return {**result, "action": "prepare", "template": template,
                "kinds": planning_tasks.CONTRIBUTIONS, "levels": records.ASSESSMENT_LEVELS,
                "editorial_checks": planning_tasks.editorial_checks(REFERENCES, "prepare", (), compact=True),
                "next": "Fill the brief from the sources. Keep the requested scope. Run first-draft ROOT "
                        "--spec BRIEF.json --compact before composing the requested preview."}
    require(not sources, "use the brief's pinned sources without --source")
    claims, order = outline(files, spec)
    if goal is not None or "goal" in spec:
        require(core.nonempty(spec.get("goal")) and (goal is None or goal == spec["goal"]),
                "goal missing or changed, update the brief before drafting")
        result["goal"] = spec["goal"]
    reporting = reporting_context(spec)
    requirements = draft_constraints.resolve(spec)
    if requirements is not None:
        result["abstract_checks"] = requirements["checks"]
        result["abstract_requirements"] = requirements
    primary = claims[spec["primary"]]
    kinds = list(dict.fromkeys([primary["kind"], *(row["kind"] for row in order)]))
    pending = {k: v for k, v in spec["assessment"].items() if v["status"] != "supported"}
    result.update(primary=spec["primary"], reader_profile=spec["reader"], problem=spec["problem"],
                  order=order, pending=pending)
    if any(k in pending and pending[k]["status"] in ("blocked", "unverified") for k in ("evidence", "narrative")):
        return {**result, "action": "narrow_or_recover", "ok": False,
                "next": "Narrow the claim or recover support and reassess. Keep any unsupported result out."}
    drafting_checks = planning_tasks.editorial_checks(REFERENCES, "first-draft", kinds, compact=True,
                                                     reporting=reporting)
    if entry:
        result.update(check_preview(root, files, entry, claims, primary, venue_conventions.resolve(conventions),
                                    kinds=kinds, drafting_checks=drafting_checks, reporting=reporting))
        if requirements is not None:
            limits = requirements["checks"]
            if limits:
                checks = draft_constraints.check(limits, result["reader"]["abstract"] or "")
                result["abstract_result"] = checks
                if checks["failures"]:
                    result.update(action="revise", next="Repair the abstract within the stated limits and recheck.")
            if requirements["unverified"] or requirements["conflicts"]:
                result.update(action="revise", next="Resolve the unverified or conflicting abstract requirements "
                              "in the brief before delivering the preview.")
        candidates = draft_results.collect(root, entry, files, result["locations"], claims,
                                           late_sections=spec.get("late_sections", []))
        digest = core.packed({"brief": spec, "entry": entry, "files": files.hashes, "conventions": conventions})
        require(review is None or isinstance(review, dict) and review.get("review_sha256") == digest,
                "stale review, repeat the readback on the current draft and brief")
        figure_reuse = draft_artifacts.summarize(result.pop("figure_reuse_candidates"), review)
        if figure_reuse is not None:
            result["figure_reuse"] = figure_reuse
            if review is not None and figure_reuse["pending"]:
                result.update(action="revise", next="Check the byte-identical figure uses against the cited originals "
                              "and resolve legitimate reuse explicitly.")
        items = draft_reporting.requirements(result["editorial_checks"])
        if items or (review and "reporting_checks" in review):
            checked_sources = {pin["path"] for pin in spec["sources"]}
            line_cache = {}
            result["reporting_evidence"] = draft_reporting.evaluate(
                items, review, files, result["checked_tex_files"],
                lambda refs: passages(files, checked_sources, refs, line_cache))
            if review is not None and result["reporting_evidence"]["pending"]:
                result.update(action="revise", next="Resolve each incomplete reporting item against the manuscript and "
                              "pinned source before delivering the preview.")
        return readback(result, digest, claims, review, candidates, items)
    rules = planning_tasks.read_principles([REFERENCES / "evaluation-methods.md"])
    items = draft_reporting.requirements(drafting_checks)
    if items:
        result["reporting_evidence"] = {"requirements": list(items.values())}
    return {**result, "action": "draft", "lenses": {k: rules[k] for k in kinds},
            "editorial_checks": drafting_checks,
            "conventions": venue_conventions.packet_view(conventions),
            "next": "Write the complete authorized preview in a new file. Start with the ordered evidence, "
                    "then write the opening. Check first-draft ROOT --spec BRIEF.json --entry PREVIEW.tex --compact "
                    "and repair it before delivery. Keep any unverified novelty and venue promise out."}
