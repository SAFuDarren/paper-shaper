"""Claim integrity: speculation, theorem relevance, sources of gains, selection and red team (#94).

Draft checks are advisory. Each family is listed once with its instances and never blocks the self-check.
Record checks validate optional fields; the only new mandatory rule (component isolation) applies when the
work directory records ``craft_contract: "2"``. Cue lists, value sets and the severity live in
``config/reader-checks.json`` under ``claim_integrity``.
"""

import json
from pathlib import Path
import re

import ladder_scan as ls
import manuscript_audit as ma
import workflow_state as core
from research_map import keyed, require

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / "config" / "reader-checks.json"
EVIDENCE_TOKEN = " EVIDENCEREF "
RULE = "craft-claim-integrity"
FAMILIES = {
    "mechanism": ("check:integrity.mechanism_unsupported",
                  "Mechanism claim in results or discussion neither links to registered evidence nor is labelled "
                  "as speculation or intuition.",
                  "Link each explanation to the figure, table, theorem or citation that tests it, or label it "
                  "(\"we hypothesize\", \"intuitively\"); ask whether you would rely on it to predict or build."),
    "gain": ("check:integrity.unattributed_gain",
             "Gain is attributed to a component without an ablation or isolated test in the passage.",
             "Point to the ablation or isolated test, or record isolation (ablation, isolated_test or reason) for "
             "the component in strengthening_plan.components, then cite it here."),
    "theorem": ("check:integrity.orphan_theorem",
                "Main-text theorem or proposition supports no recorded claim.",
                "Name the claim it supports in theorem_support (figure_plan or section_plan), or move it to the "
                "appendix or drop it."),
    "informal": ("check:integrity.informal_label",
                 "Statement recorded as informal is not labelled informal in the draft.",
                 "Add an [Informal] title to the theorem environment, or record the statement as formal."),
    "selection": ("check:integrity.example_selection",
                  "Caption shows examples without saying how they were selected.",
                  "State the selection in the caption (randomly drawn, all cases, or the criterion used)."),
}


def config():
    data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    return data["claim_integrity"]


def _regex(patterns):
    return re.compile("|".join("(?:" + p + ")" for p in patterns), re.I)


def _cues(cfg):
    return {key: _regex(cfg[key]) for key in (
        "result_sections", "mechanism_cues", "mechanism_exclusions", "speculation_labels", "evidence_cues",
        "gain_cues", "attribution_cues", "isolation_cues", "informal_labels", "example_cues", "selection_cues")}


# ---------------------------------------------------------------- draft scan

def _main_pieces(root, tex_paths, files):
    """Main-text source pieces in reading order as (section title, path, first line, text)."""
    pieces, title = [], ""
    for chunk in ls.traverse_latex(root, tex_paths, files=files):
        if chunk["in_appendix_at_start"]:
            continue
        src, base = chunk["source"], chunk["start_line"]
        cut = ls.APPENDIX_RE.search(src)
        src = src[:cut.start()] if cut else src
        pos = 0
        for match in ls.SECTION_RE.finditer(src):
            pieces.append((title, chunk["path"], base + src.count("\n", 0, pos), src[pos:match.start()]))
            group, after = ma.latex_group(src, match.end() - 1, "}")
            title, pos = ls._strip_latex_commands(group or ""), after
        pieces.append((title, chunk["path"], base + src.count("\n", 0, pos), src[pos:]))
    return pieces


def _sentences(text, start_line):
    for kind, line, para in ls._paragraphs_from_piece(text, start_line):
        if kind != "para":
            continue
        marked = ls.CITE_TOKEN_RE.sub(EVIDENCE_TOKEN, ls.REF_TOKEN_RE.sub(EVIDENCE_TOKEN, para))
        rows = marked.splitlines()
        for sentence in ls._split_sentences(marked):
            lead = " ".join(sentence.split()[:3])
            offset = next((i for i, row in enumerate(rows) if lead and lead in " ".join(row.split())), 0)
            yield line + offset, sentence, marked


def _classify(sentence, paragraph, cues):
    """Return (family, flagged) for one sentence, or (None, False) when it makes no mechanism claim."""
    labelled = bool(cues["speculation_labels"].search(sentence))
    linked = "EVIDENCEREF" in sentence or bool(cues["evidence_cues"].search(sentence))
    if cues["gain_cues"].search(sentence) and cues["attribution_cues"].search(sentence):
        isolated = bool(cues["isolation_cues"].search(paragraph))
        return "gain", not (labelled or isolated)
    if cues["mechanism_cues"].search(sentence) and not cues["mechanism_exclusions"].search(sentence):
        return "mechanism", not (labelled or linked)
    return None, False


def _theorems(pieces, envs):
    refs, found = set(), []
    for _, path, start, text in pieces:
        for match in ls.REF_TOKEN_RE.finditer(text):
            refs.update(label.strip() for label in match.group(1).split(","))
        for block in ls._extract_env_blocks(text, envs):
            label = ls.LABEL_TOKEN_RE.search(block["body"])
            title = re.match(r"\s*\[([^\]]*)\]", block["body"])
            found.append({"env": block["env"], "label": label.group(1).strip() if label else None,
                          "title": title.group(1) if title else "", "path": path,
                          "line": start + block["line"] - 1})
    return found, refs


def _theorem_instances(pieces, cfg, cues, support):
    found, refs = _theorems(pieces, tuple(cfg["theorem_envs"]))
    orphan, informal = [], []
    records = {row.get("id"): row for row in support or [] if isinstance(row, dict)}
    for thm in found:
        where = {"path": thm["path"], "line": thm["line"], "label": thm["label"]}
        if support is None:
            if thm["label"] and thm["label"] not in refs:
                orphan.append({**where, "reason": "never referenced from the main text"})
            continue
        row = records.get(thm["label"])
        if not row or row.get("placement") != "main" or not core.nonempty(row.get("claim_id")):
            orphan.append({**where, "reason": "no theorem_support entry names its claim in the main text"})
        elif row.get("statement") == "informal" and not cues["informal_labels"].search(thm["title"]):
            informal.append(where)
    return orphan, informal


def _selection_instances(pieces, cues):
    rows = []
    for _, path, start, text in pieces:
        for block in ls._extract_env_blocks(text, ls.FLOAT_ENVS):
            caption = ls._extract_caption(block["body"]) or ""
            plain = ls._strip_latex_commands(caption)
            if cues["example_cues"].search(plain) and not cues["selection_cues"].search(plain):
                rows.append({"path": path, "line": start + block["line"] - 1, "text": plain[:200]})
    return rows


def scan(root, tex_paths, *, files=None, theorem_support=None):
    """List unsupported mechanism claims, unattributed gains, orphan theorems and unexplained example picks.

    ``theorem_support`` is the merged list of approved theorem_support rows, or None for a draft without
    records; then a main-text theorem counts as an orphan only when its label is never referenced.
    """
    cfg = config()
    cues = _cues(cfg)
    files = files if files is not None else ma.Files(root)
    pieces = _main_pieces(root, tex_paths, files)
    instances = {name: [] for name in FAMILIES}
    examined = {"mechanism": 0, "gain": 0}
    for title, path, start, text in pieces:
        if not cues["result_sections"].search(title):
            continue
        for line, sentence, paragraph in _sentences(text, start):
            family, flagged = _classify(sentence, paragraph, cues)
            if family is None:
                continue
            examined[family] += 1
            if flagged:
                quote = sentence.replace(EVIDENCE_TOKEN.strip(), "[ref]")
                instances[family].append({"path": path, "line": line, "section": title, "text": quote[:240]})
    instances["theorem"], instances["informal"] = _theorem_instances(pieces, cfg, cues, theorem_support)
    instances["selection"] = _selection_instances(pieces, cues)
    findings = []
    for name, (check_id, message, fix_form) in FAMILIES.items():
        rows = instances[name]
        if not rows:
            continue
        first = rows[0]
        findings.append({
            "check_id": check_id, "rule": RULE, "layer": "L3", "cost_quantity": "fidelity",
            "severity": cfg["severity"], "advisory": True,
            "location": {"path": first["path"], "line": first["line"]},
            "message": f"{message} ({len(rows)} passage{'s' if len(rows) != 1 else ''})",
            "fix_form": fix_form, "instances": rows,
        })
    return {"version": "1", "advisory": True, "examined": examined,
            "flagged": {name: len(rows) for name, rows in instances.items()}, "findings": findings}


def approved_theorem_support(state, work):
    """Merge theorem_support rows from approved R05/R06 figure and section plans; None when none exist."""
    rows = {}
    for node in state.get("nodes", []):
        if node.get("status") != "approved" or node.get("round") not in {"R05", "R06"}:
            continue
        for art in node.get("artifacts", []):
            if art.get("role") not in {"figure_plan", "section_plan"} or not art["path"].endswith(".json"):
                continue
            try:
                data = json.loads(core.file_path(work, art["path"]).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            for row in data.get("theorem_support") or []:
                if isinstance(row, dict) and core.nonempty(row.get("id")):
                    rows[row["id"]] = row
    return list(rows.values()) or None


# ---------------------------------------------------------------- record checks

def _text(row, fields, label):
    for field in fields.split():
        require(core.nonempty(row.get(field)), label + ": missing " + field)


def _locations(refs, allowed, label):
    require(isinstance(refs, list) and refs, label + ": name the mapped evidence (path, start, end)")
    for ref in refs:
        require(isinstance(ref, dict) and any(all(ref.get(k) == src.get(k) for k in ("path", "start", "end"))
                                              for src in allowed),
                label + ": evidence location is absent from the research map; cite a mapped source")


COMPARISON_AXES = ("task", "access", "metric", "resources", "tuning")


UNKNOWN = {"unknown", "unspecified", "?", "n/a", "待核"}


def selection(record):
    """Check one evaluation split at the level of independent units, as recorded."""
    require(isinstance(record, dict) and record.get("claim") in ("independent", "exploratory"),
            "selection.claim must be independent or exploratory")
    _text(record, "basis", "selection")
    groups = []
    for name in ("selected_on", "evaluated_on"):
        units = record.get(name)
        require(isinstance(units, list) and all(core.nonempty(u) for u in units),
                "selection." + name + " must list unit IDs")
        groups.append({u.strip().casefold() for u in units})
    chosen, tested = groups
    require(tested, "selection needs evaluation units")
    overlap = sorted(chosen & tested)
    unknown = bool((chosen | tested) & UNKNOWN)
    if record["claim"] == "independent":
        require(not overlap and not unknown, "independent evaluation has overlapping or unknown units")
    return {"claim": record["claim"], "basis": record["basis"], "overlap": overlap,
            "status": "unknown" if unknown else "reused" if overlap else "separate_as_recorded"}


def protocol(record):
    """Compare recorded conditions, never the validity of a scientific inference."""
    require(isinstance(record, dict) and record.get("claim") in ("matched", "scoped"),
            "protocol needs a matched or scoped claim")
    axes = record.get("axes")
    require(isinstance(axes, dict) and all(core.nonempty(k) for k in axes), "protocol needs named axes")
    different, unknown = [], []
    for name in dict.fromkeys((*COMPARISON_AXES, *axes)):
        pair = axes.get(name, [None, None])
        require(isinstance(pair, list) and len(pair) == 2 and all(x is None or core.nonempty(x) for x in pair),
                name + ": expected two comparable strings or nulls")
        if any(x is None or x.strip().casefold() in UNKNOWN for x in pair):
            unknown.append(name)
        elif pair[0].strip() != pair[1].strip():
            different.append(name)
    if record["claim"] == "matched":
        require(not different and not unknown,
                "cannot assert matched conditions, different or unknown: " + ", ".join(different + unknown))
    else:
        _text(record, "limit", "scoped comparison")
    return {"status": "different" if different else "unknown" if unknown else "aligned_as_recorded",
            "different": different, "unknown": unknown, "claim": record["claim"], "limit": record.get("limit")}


def components(plan, claims, craft_contract=None):
    """Validate optional strengthening_plan.components; under craft_contract 2 each needs isolation."""
    rows = plan.get("components")
    if rows is None or rows == []:
        return
    cfg = config()
    for cid, row in keyed(rows, "strengthening components").items():
        label = "strengthening_plan/components/" + cid
        _text(row, "component", label)
        ids = row.get("claim_ids")
        require(isinstance(ids, list) and ids and len(set(ids)) == len(ids) and set(ids) <= set(claims),
                label + ": claim_ids must name the distinct research-map claims that say this component matters")
        isolation = row.get("isolation")
        if isolation is None:
            require(craft_contract != "2",
                    label + ": component claim has no isolation; add isolation with kind ablation, isolated_test "
                    "or reason (and baseline_tuning for tests), or drop the component claim")
            continue
        require(isinstance(isolation, dict) and isolation.get("kind") in cfg["isolation_kinds"],
                label + ": isolation.kind must be one of " + ", ".join(cfg["isolation_kinds"]))
        if isolation["kind"] == "reason":
            _text(isolation, "reason", label + "/isolation")
        else:
            sources = [src for key in ids for src in claims[key].get("sources", [])]
            _locations(isolation.get("evidence"), sources, label + "/isolation")
            if "selection" in isolation:
                selection(isolation["selection"])
            if "protocol" in isolation:
                protocol(isolation["protocol"])
            else:
                _text(isolation, "baseline_tuning", label + "/isolation (legacy description only)")


def theorem_support(rows, claims, label):
    """Validate optional theorem_support rows: a main-text theorem names the claim it supports."""
    if rows is None:
        return
    cfg = config()
    for tid, row in keyed(rows, label + " theorem_support").items():
        where = label + "/theorem_support/" + tid
        require(row.get("placement") in cfg["theorem_placements"],
                where + ": placement must be one of " + ", ".join(cfg["theorem_placements"]))
        statement = row.get("statement", "formal")
        require(statement in {"formal", "informal"}, where + ": statement must be formal or informal")
        claim = row.get("claim_id")
        if row["placement"] == "main":
            require(core.nonempty(claim), where + ": main-text theorem supports no claim; set claim_id to the "
                    "claim it supports, or set placement to appendix or drop")
        if claim is not None:
            require(claim in claims, where + ": unknown claim_id " + str(claim))


def display_item(item, label):
    """Validate optional example_selection and timing on one figure_plan item."""
    cfg = config()
    pick = item.get("example_selection")
    if pick is not None:
        require(isinstance(pick, dict) and pick.get("method") in cfg["example_selection_methods"],
                label + ": example_selection.method must be one of " + ", ".join(cfg["example_selection_methods"]))
        if pick["method"] == "criterion":
            _text(pick, "criterion why_not_random", label + "/example_selection")
    timing = item.get("timing")
    if timing is not None:
        require(timing in cfg["timing_values"], label + ": timing must be one of " + ", ".join(cfg["timing_values"]))
        if timing == "post_hoc":
            labels = _regex(cfg["post_hoc_labels"])
            require(labels.search(str(item.get("caption_requirements") or "")),
                    label + ": post hoc result must be labelled in the text; add \"post hoc\" to "
                    "caption_requirements")


def plan_integrity(data, claims, label):
    """Validate the #94 optional fields of a figure_plan or section_plan record."""
    theorem_support(data.get("theorem_support"), claims, label)
    for row in data.get("items") or []:
        if isinstance(row, dict):
            display_item(row, label + "/" + str(row.get("id")))


def red_team(role, research, required=False):
    """Validate the optional mock_review red_team role: the strongest contrary result in the project's records."""
    if role is None:
        require(not required, "mock_review: add roles.red_team with the strongest contrary result found in the "
                "research map (required at R08 under craft_contract 2)")
        return
    cfg = config()
    label = "mock_review/red_team"
    require(isinstance(role, dict), label + ": role entry must be an object")
    _text(role, "verdict_summary", label)
    require(isinstance(role.get("findings"), list), label + ": findings must be a list (it may be empty)")
    contrary = role.get("strongest_contrary")
    require(isinstance(contrary, dict), label + ": record strongest_contrary")
    bearing = contrary.get("bearing")
    require(bearing in cfg["red_team_bearings"],
            label + ": strongest_contrary.bearing must be one of " + ", ".join(cfg["red_team_bearings"]))
    if bearing == "none_found":
        _text(contrary, "searched", label + "/strongest_contrary")
        return
    claims = {claim["id"]: claim for claim in research["claims"]}
    require(contrary.get("claim_id") in claims, label + ": strongest_contrary.claim_id must be a research-map claim")
    _text(contrary, "result", label + "/strongest_contrary")
    sources = [src for claim in claims.values() for src in claim.get("sources", [])]
    _locations(contrary.get("evidence"), sources, label + "/strongest_contrary")


def red_team_skeleton():
    return {"verdict_summary": None, "findings": [],
            "strongest_contrary": {"claim_id": None, "result": None, "bearing": None,
                                   "evidence": [{"path": None, "start": None, "end": None}]}}
