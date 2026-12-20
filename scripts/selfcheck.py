"""Bounded self-check loop with ladder checks, lint, displays, retelling, and no-metric-gaming (#63)."""

from collections import Counter
import json
from pathlib import Path
import re

import manuscript_audit as ma
import claim_integrity
import displays
import template_checks
import ladder_scan as ls
import wording_lint as wl
import wording_radar
import workflow_state as core
import venue_conventions

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / "config" / "reader-checks.json"

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}
GAMING_PAIRS = {
    "check:l3.paragraph_length": {"check:counter.short_para_run"},
    "check:l3.unanchored_prose_run": {"check:counter.short_para_run", "check:l3.list_share"},
    "check:l3.numbers_in_prose": {"check:counter.tiny_table"},
    "check:display.sparse_single_panel": {"check:counter.floats_per_page"},
    "check:display.float_distance": {"check:counter.floats_per_page"},
}
STOPWORDS = {
    "the", "and", "for", "that", "with", "this", "from", "under", "into", "over",
    "our", "their", "these", "those", "which", "when", "where", "while", "using",
    "across", "about", "between", "without", "within", "show", "shows", "paper",
}


def load_defaults():
    if REGISTRY_PATH.is_file():
        return json.loads(REGISTRY_PATH.read_text(encoding="utf-8")).get("defaults", {})
    return {}


def _finding(check_id, rule, layer, cost_quantity, severity, location, message, fix_form, **extra):
    row = {
        "check_id": check_id,
        "rule": rule,
        "layer": layer,
        "cost_quantity": cost_quantity,
        "severity": severity,
        "location": location,
        "message": message,
        "fix_form": fix_form,
    }
    row.update(extra)
    return row


def _content_tokens(text):
    if not text:
        return set()
    en = {w.lower() for w in ls.WORD_RE.findall(text) if len(w) >= 4 and w.lower() not in STOPWORDS}
    cjk = set(ls.CJK_RE.findall(text))
    return en | cjk


BROAD = re.compile(r"\b(?:for (?:all|every|any)|universally|unconditionally|without assumptions)\b|任意|所有|无条件", re.I)
LIMITED = re.compile(r"\b(?:fixed|finite|only (?:if|for|under)|assuming|provided that|restricted to)\b|固定|有限|仅在|仅对", re.I)


def scope_alerts(ladder_report, l0_claim=None):
    """Route potentially incompatible quantifiers for inspection. No entailment inference."""
    side = ladder_report.get("ladder", ladder_report).get("claim_layers_side_by_side", {})
    anchors = [l0_claim, *side.get("main_theorems", []), *side.get("display_leads", [])]
    candidates = [(name, side.get(name)) for name in ("title", "abstract", "conclusion")]
    candidates.extend(("contribution", s) for s in side.get("contributions", []))
    alerts = []
    for layer, text in candidates:
        for sentence in re.split(r"(?<=[.!?。！？])\s*", text or ""):
            if not BROAD.search(sentence) or LIMITED.search(sentence):
                continue
            for anchor in anchors:
                if anchor and LIMITED.search(anchor) and len(_content_tokens(anchor) & _content_tokens(sentence)) >= 2:
                    alerts.append(_finding(
                        "check:l2.scope_shift", "craft-l2", "L2", "fidelity", "high",
                        {"layer": layer}, "Potential scope change between a broad summary and bounded evidence.",
                        "Check the quantifier and restore its conditions unless a broader result is supported.",
                        advisory=True, summary=sentence, evidence=anchor))
                    break
    return alerts


def check_cross_layer_consistency(ladder_report, *, l0_claim=None, central_concept=None):
    """Verify title, abstract, displays, theorems, and conclusion align with L0 / central_concept."""
    side = (ladder_report or {}).get("ladder", {}).get("claim_layers_side_by_side", {})
    anchor_text = " ".join(x for x in (l0_claim, central_concept) if x)
    if not anchor_text:
        anchor_text = " ".join(x for x in (side.get("title"), side.get("abstract")) if x)
    anchor_tokens = _content_tokens(anchor_text)
    if not anchor_tokens:
        return []

    findings = scope_alerts(ladder_report, l0_claim)
    layers = [
        ("title", side.get("title")),
        ("abstract", side.get("abstract")),
        ("conclusion", side.get("conclusion")),
    ]
    if side.get("display_leads"):
        layers.append(("display_leads", " ".join(side["display_leads"])))
    if side.get("main_theorems"):
        layers.append(("main_theorems", " ".join(side["main_theorems"])))

    for layer_name, text in layers:
        if not text:
            continue
        toks = _content_tokens(text)
        overlap = anchor_tokens & toks
        if toks and not overlap:
            findings.append(_finding(
                "check:l2.cross_layer_consistency", "craft-l2", "L2", "fidelity", "high",
                {"layer": layer_name},
                f"Layer '{layer_name}' shares no core terms with the L0 claim / central concept.",
                "Align every claim-carrying layer so it states the same L0 claim at its own resolution.",
            ))
    return findings


def build_retelling_packets(ladder_report, *, skim_path=None, display_images=None):
    """Build strictly blinded packets for the three cold-reader readings (no project context)."""
    ladder = (ladder_report or {}).get("ladder", {})
    side = ladder.get("claim_layers_side_by_side", {})
    leads = [item["text"] for item in ladder.get("lead_sentences", [])]
    displays_list = [
        {
            "label": d.get("label"),
            "kind": d.get("kind"),
            "caption": d.get("caption"),
            "caption_first_sentence": d.get("caption_first_sentence"),
        }
        for d in ladder.get("displays", [])
        if not d.get("in_appendix")
    ]
    images = list(display_images or [])
    skim_packet = {
        "blind": True,
        "reading": "skim_path",
        "skim_path": list(skim_path or ["title", "abstract", "sections", "main_theorems", "displays", "lead_sentences"]),
        "sections": [s["title"] for s in ladder.get("sections", []) if not s.get("in_appendix")],
        "main_theorems": side.get("main_theorems", []),
        "title": side.get("title"),
        "abstract": side.get("abstract"),
        "displays": displays_list,
        "display_images": images,
        "lead_sentences": leads,
        "prompt": "Without any outside context, retell the problem, main claim, and supporting evidence.",
    }
    displays_packet = {
        "blind": True,
        "reading": "displays_only",
        "displays": displays_list,
        "display_images": images,
        "prompt": "Using only the displays, images, and captions (no prose), state what each display shows and how it supports the claim.",
    }
    l0_chain_hop1 = {
        "blind": True,
        "reading": "l0_chain_hop1",
        "main_theorems": side.get("main_theorems", []),
        "title": side.get("title"),
        "abstract": side.get("abstract"),
        "displays": displays_list,
        "display_images": images,
        "conclusion": side.get("conclusion"),
        "prompt": "Summarize the problem, claim, and key evidence in one short paragraph for a colleague.",
    }
    return {
        "skim_path": skim_packet,
        "displays_only": displays_packet,
        "l0_chain_hop1": l0_chain_hop1,
    }


def validate_retelling_record(record):
    """Validate a structured three-reading cold-reader retelling record."""
    if not isinstance(record, dict) or record.get("version") != "1":
        raise ValueError("retelling record needs version '1'")
    readings = record.get("readings")
    if not isinstance(readings, dict):
        raise ValueError("retelling record needs a readings object")
    for key in ("skim_path", "displays_only"):
        if key in readings:
            entry = readings[key]
            if not isinstance(entry, dict):
                raise ValueError(f"retelling reading '{key}' must be an object")
            for field in ("problem", "claim", "evidence"):
                if not core.nonempty(entry.get(field)):
                    raise ValueError(f"retelling reading '{key}' missing {field}")
            if not isinstance(entry.get("matches_l0"), bool):
                raise ValueError(f"retelling reading '{key}' needs boolean matches_l0")
            quotes = entry.get("quoted_passages")
            if not isinstance(quotes, list) or not quotes or not all(core.nonempty(q) for q in quotes):
                raise ValueError(f"retelling reading '{key}' needs quoted_passages")
    if "l0_chain" in readings:
        chain = readings["l0_chain"]
        if not isinstance(chain, dict):
            raise ValueError("retelling l0_chain must be an object")
        for field in ("hop1_retelling", "hop2_one_sentence"):
            if not core.nonempty(chain.get(field)):
                raise ValueError("retelling l0_chain missing " + field)
        if not isinstance(chain.get("matches_l0"), bool):
            raise ValueError("retelling l0_chain needs boolean matches_l0")
        quotes = chain.get("quoted_passages")
        if not isinstance(quotes, list) or not quotes or not all(core.nonempty(q) for q in quotes):
            raise ValueError("retelling l0_chain needs quoted_passages")
    if not ({"skim_path", "displays_only", "l0_chain"} & set(readings)):
        raise ValueError("retelling record must contain at least one reading")
    return True


def retelling_findings(record, *, l0_claim=None):
    """Convert mismatches in a validated cold-reader retelling record into high-priority findings."""
    validate_retelling_record(record)
    findings = []
    readings = record["readings"]
    for key in ("skim_path", "displays_only"):
        if key not in readings:
            continue
        entry = readings[key]
        if not entry["matches_l0"]:
            reason = entry.get("mismatch_reason") or f"Cold-reader {key} retelling diverged from L0."
            findings.append(_finding(
                "check:retelling.skim_path", "craft-l2", "L2", "layered_access", "high",
                {"reading": key},
                f"Cold-reader '{key}' mismatch: {reason}",
                "Tighten the skim layer / display captions so a cold reader recovers L0 directly.",
                outranks_metrics=True,
                quoted_passages=entry["quoted_passages"],
            ))
    if "l0_chain" in readings:
        chain = readings["l0_chain"]
        if not chain["matches_l0"]:
            reason = chain.get("mismatch_reason") or "Two-hop retelling lost the L0 claim."
            findings.append(_finding(
                "check:retelling.l0_chain", "craft-l0", "L0", "layered_access", "high",
                {"reading": "l0_chain"},
                f"L0 two-hop retelling mismatch: {reason}",
                "Clarify the central concept and L0 hook, or reopen R04 if compression failed.",
                outranks_metrics=True,
                quoted_passages=chain["quoted_passages"],
            ))
    return findings


def check_metric_gaming(before_findings, after_findings, *, before_report=None, after_report=None):
    """Reject a revision that removes a finding by creating its paired counter-finding.

    With both reports, also reject a tone rewrite that deletes an in-place limitation statement (#92).
    """
    before_counts = Counter(f["check_id"] for f in before_findings)
    after_counts = Counter(f["check_id"] for f in after_findings)
    violations = []
    for src_check, counter_checks in GAMING_PAIRS.items():
        if before_counts[src_check] > after_counts[src_check]:
            for ccheck in sorted(counter_checks):
                if after_counts[ccheck] > before_counts[ccheck]:
                    violations.append({
                        "removed_check": src_check,
                        "introduced_counter": ccheck,
                        "before_counter_count": before_counts[ccheck],
                        "after_counter_count": after_counts[ccheck],
                        "reason": f"Revision reduced {src_check} by introducing counter-finding {ccheck}.",
                    })
    if before_report is not None and after_report is not None:
        violations.extend(wording_radar.limitation_guard(before_report, after_report))
    return {"gamed": bool(violations), "violations": violations}


def run_checks(root, tex_paths=(), *, aux_path=None, build_log_path=None, terms=None,
               notation_ledger=None, author_preferences=None, workflow_ids=None,
               l0_claim=None, central_concept=None, manifests=None, visual_checks=None,
               retelling=None, compression_failures=None, approved_passages=None,
               severity_threshold="medium", files=None, conventions=None, craft_contract=None,
               residual_reasons=None, theorem_support=None, include_ladder=False, ladder_report=None):
    """Run all applicable layer checks and produce a digest-bound self-check report.

    Template checks (#93) and radar families (#92) apply under craft_contract "2"; claim-integrity families
    (#94) and other advisory findings never block; residual_reasons maps a radar family to one reason.
    """
    reasons = wording_radar.check_residual_reasons(residual_reasons)
    all_findings = []
    ladder_rep = None
    wording_rep = None
    display_rep = None
    theorem_rep = None

    effects = venue_conventions.effects(conventions) if conventions else {"thresholds": {}, "suppress": []}
    if tex_paths:
        files = files if files is not None else ma.Files(root)
        ladder_rep = ladder_report or ls.scan(
            root, tex_paths, aux_path=aux_path, build_log_path=build_log_path,
            notation_ledger=notation_ledger, all_findings=True, files=files,
            thresholds=effects["thresholds"] or None,
        )
        all_findings.extend(ladder_rep["findings"])

        wording_rep = wl.lint(
            root, tex_paths, terms=terms, notation_ledger=notation_ledger,
            author_preferences=author_preferences, workflow_ids=workflow_ids, files=files,
            thresholds=effects["thresholds"] or None, conventions=conventions,
        )
        all_findings.extend(wording_radar.apply_contract(wording_rep["findings"], craft_contract))

        all_findings.extend(check_cross_layer_consistency(
            ladder_rep, l0_claim=l0_claim, central_concept=central_concept,
        ))

        display_rep = displays.check_figure_files(root, tex_paths, manifests=manifests, files=files)
        all_findings.extend(display_rep["findings"])

        theorem_rep = displays.check_theorem_displays(root, tex_paths, files=files)
        all_findings.extend(theorem_rep["findings"])

        # Claim-integrity families are advisory: listed once each, never blocking (#94).
        all_findings.extend(claim_integrity.scan(root, tex_paths, files=files,
                                                 theorem_support=theorem_support)["findings"])
        if craft_contract == "2":
            all_findings.extend(template_checks.check(root, tex_paths, files=files)["findings"])

    for vc in (visual_checks or []):
        all_findings.extend(displays.visual_check_findings(vc))

    if retelling is not None:
        all_findings.extend(retelling_findings(retelling, l0_claim=l0_claim))

    all_findings = [f for f in all_findings if f.get("check_id") not in set(effects["suppress"])]

    # Protect author-approved passages from metric-only rewrites
    approved_set = set(approved_passages or [])
    for f in all_findings:
        loc_path = f.get("location", {}).get("path")
        if loc_path and loc_path in approved_set and not f.get("outranks_metrics"):
            f["author_approved_residual"] = True
        if wording_radar.is_radar(f) and f["family"] in reasons:
            f["residual_reason"] = reasons[f["family"]]

    reopen_recs = []
    if compression_failures and isinstance(compression_failures.get("failures"), list):
        for cf in compression_failures["failures"]:
            reopen_recs.append({
                "id": cf["id"],
                "target": cf["target"],
                "reopen_stage": cf["reopen_stage"],
                "reason": cf["suspected_cause"],
            })
    for f in all_findings:
        if f["check_id"] == "check:retelling.l0_chain":
            reopen_recs.append({
                "id": "retelling_l0_chain",
                "target": "l0",
                "reopen_stage": "R04",
                "reason": f["message"],
            })

    thresh_rank = SEVERITY_ORDER.get(severity_threshold, 1)
    blocking = [
        f for f in all_findings
        if SEVERITY_ORDER.get(f["severity"], 9) <= thresh_rank
        and not f.get("author_approved_residual") and not f.get("advisory") and not f.get("residual_reason")
    ]
    all_findings.sort(key=lambda f: (0 if f.get("outranks_metrics") else 1, SEVERITY_ORDER.get(f["severity"], 9), f["check_id"]))

    payload = {
        "version": "1",
        "passed": (len(blocking) == 0 and len(reopen_recs) == 0),
        "severity_threshold": severity_threshold,
        "total_findings": len(all_findings),
        "blocking_count": len(blocking),
        "counts_by_severity": dict(Counter(f["severity"] for f in all_findings)),
        "counts_by_check": dict(Counter(f["check_id"] for f in all_findings)),
        "reopen_recommended": reopen_recs,
        "findings": all_findings,
        "residuals": [
            {"check_id": f["check_id"], "severity": f["severity"], "location": f["location"],
             "reason": f.get("residual_reason") or ("author-approved passage preserved" if f.get("author_approved_residual") else "")}
            for f in all_findings
            if (f in blocking or f.get("author_approved_residual")) and not wording_radar.is_radar(f)
        ] + wording_radar.residual_rows(all_findings, blocking, reasons),
    }
    if tex_paths:
        payload["draft"] = ma.source_snapshot(files, tex_paths)
    if wording_rep and wording_rep.get("limitation_statements"):
        payload["limitation_statements"] = wording_rep["limitation_statements"]
    if include_ladder and ladder_rep:
        payload["reader_scan"] = {k: ladder_rep[k] for k in ("ladder", "checked_tex_files")}
    payload["report_sha256"] = core.packed(payload)
    return payload


def run_loop(check_fn, revise_fn, *, max_rounds=None, severity_threshold="medium"):
    """Run bounded self-check and revision loop with metric-gaming rejection."""
    cfg = load_defaults()
    if max_rounds is None:
        max_rounds = int(cfg.get("selfcheck_max_rounds", 3))
    history = []
    current = check_fn(0)
    before_count = current["total_findings"]
    history.append({"round": 0, "total_findings": current["total_findings"],
                    "blocking_count": current["blocking_count"], "passed": current["passed"]})
    rejected_rounds = []

    for rnd in range(1, max_rounds + 1):
        if current["passed"] or current["reopen_recommended"]:
            break
        revise_fn(rnd, current)
        candidate = check_fn(rnd)
        gaming = check_metric_gaming(current["findings"], candidate["findings"],
                                     before_report=current, after_report=candidate)
        if gaming["gamed"]:
            rejected_rounds.append({"round": rnd, "gaming": gaming["violations"]})
            history.append({"round": rnd, "rejected": True, "gaming": gaming["violations"]})
            continue
        current = candidate
        history.append({"round": rnd, "rejected": False, "total_findings": current["total_findings"],
                        "blocking_count": current["blocking_count"], "passed": current["passed"]})

    return {
        "version": "1",
        "max_rounds": max_rounds,
        "rounds_executed": len(history) - 1,
        "before_findings_count": before_count,
        "after_findings_count": current["total_findings"],
        "passed": current["passed"],
        "rejected_metric_gaming": rejected_rounds,
        "reopen_recommended": current["reopen_recommended"],
        "residuals": current["residuals"],
        "report": current,
        "report_sha256": current["report_sha256"],
        "history": history,
    }


def validate_delivery_selfcheck(report, *, expected_sha256=None):
    """Verify a submitted self-check report matches its digest and either passed or explains every residual."""
    if not isinstance(report, dict) or report.get("version") != "1":
        raise ValueError("selfcheck_report needs version '1'")
    if expected_sha256 is not None and report.get("report_sha256") != expected_sha256:
        raise ValueError("selfcheck_report digest does not match self_check.report_sha256")
    if report.get("passed") is True:
        return True
    residuals = report.get("residuals")
    if not isinstance(residuals, list) or not residuals:
        raise ValueError("failed self-check cannot be submitted without recorded residuals and reasons")
    for idx, item in enumerate(residuals, 1):
        if not isinstance(item, dict) or not core.nonempty(item.get("reason")):
            raise ValueError(f"self-check residual[{idx}] requires a non-empty reason")
    return True


def render_summary(report, *, include_digest=True):
    """Render a compact one-screen Markdown summary of self-check status for author review."""
    status = "PASS" if report.get("passed") else "RESIDUALS RECORDED"
    digest = f" (`{report.get('report_sha256', '')[:12]}`)" if include_digest else ""
    lines = [
        "## Self-check summary",
        "",
        f"- **Status**: {status}{digest}",
        f"- **Findings**: {report.get('total_findings', 0)} total, {report.get('blocking_count', 0)} blocking",
    ]
    if report.get("reopen_recommended"):
        recs = ", ".join(f"{r['reopen_stage']} ({r['target']})" for r in report["reopen_recommended"])
        lines.append(f"- **Reopen recommended**: {recs}")
    residuals = report.get("residuals") or []
    if residuals:
        lines.append("")
        lines.append("| Check | Severity | Reason |")
        lines.append("| --- | --- | --- |")
        for r in residuals[:10]:
            reason = str(r.get("reason") or "(no reason)").replace("|", "\\|")
            lines.append(f"| `{r.get('check_id', '')}` | {r.get('severity', '')} | {reason} |")
    lines.append("")
    return "\n".join(lines)
