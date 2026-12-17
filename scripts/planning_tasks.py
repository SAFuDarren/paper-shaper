"""Select planning guidance and assemble the stateless shaping contract."""

from pathlib import Path
import re

import editorial


TASKS = {
    "venue": ("venue",),
    "contribution": ("contribution",),
    "narrative": ("argument", "narrative"),
    "results": ("argument", "results"),
    "strengthening": ("strengthening",),
    "writing": ("frontmatter", "exposition", "notation", "reader-model", "craft-carrier",
                "craft-l3-paragraphs", "craft-l3-math", "craft-l3-argument",
                "craft-l3-experiments", "craft-l3-sentences", "craft-l3-tone", "craft-counter-rules"),
    "figures": ("figures", "results", "craft-carrier", "craft-displays", "craft-counter-rules"),
    "rebuttal": ("rebuttal",),
    "shaping": ("results", "strengthening", "narrative", "venue"),
    "diagnose": ("rigor", "argument"),
    "review": ("contribution", "rigor", "argument", "narrative", "results", "strengthening",
               "frontmatter", "figures", "craft-carrier", "reader-model", "craft-counter-rules"),
    "revise": ("reader-model", "revision-passes", "compression-failure", "craft-counter-rules"),
    "xray": ("reader-model", "xray"),
}
TASK_CAPABILITIES = {
    "venue": ("venue-research", "literature-search", "paper-reading"),
    "contribution": ("literature-search", "paper-reading", "citation-verification"),
    "narrative": ("argument-planning", "paper-reading"),
    "results": ("argument-planning", "statistics-review", "data-availability"),
    "strengthening": ("literature-search", "statistics-review", "paper-review"),
    "writing": ("academic-writing", "citation-verification", "data-availability"),
    "figures": ("scientific-figure", "statistics-review"),
    "rebuttal": ("rebuttal-drafting", "citation-verification", "paper-review"),
    "shaping": ("literature-search", "paper-reading", "venue-research", "paper-review",
                "statistics-review", "scientific-figure"),
    "diagnose": ("argument-planning", "paper-review", "statistics-review", "literature-search"),
    "review": ("paper-review", "citation-verification", "statistics-review"),
    "revise": ("paper-review", "academic-writing", "statistics-review"),
    "xray": ("paper-reading", "literature-search"),
}
CONTRIBUTIONS = ("theory", "empirical", "causal", "tool", "benchmark", "negative")
DOMAINS = ("physics-math", "cs-ai-systems", "bio-med", "chem-materials-eng", "social-econ")
VENUE_TYPES = ("multidisciplinary-flagship", "flagship-letter", "archival-disciplinary",
               "premier-conference", "soundness-first", "review-perspective-benchmark")
VENUE_TASKS = ("venue", "shaping")
VENUE_CONTEXT_TASKS = (*VENUE_TASKS, "writing", "figures", "review", "revise")
REVIEW_ARTICLE_NAMES = r"(?:systematic|scoping|narrative|umbrella|rapid)\s+review|review\s+(?:article|paper|manuscript)"
REVIEW_ARTICLE_ZH = (
    r"(?:系统(?:性)?|范围|叙述性|文献)?综述"
    r"(?!(?:检索|筛选|评估|评价|综合)?(?:方法|技术|算法|工具|基准|模型))(?:论文|文章|稿件)?"
)
REVIEW_ARTICLE_REQUEST = re.compile(
    rf"\b(?:write|draft|compose|prepare|outline|structure|plan)\s+(?:(?:an?|the|my|our|this)\s+)?(?:full\s+|complete\s+)?"
    rf"(?:(?:an?\s+)?outline\s+(?:of|for)\s+(?:(?:an?|the|my|our|this)\s+)?)?"
    rf"(?:{REVIEW_ARTICLE_NAMES})\b(?!\s+(?:(?:search|screening|evaluation)\s+)?(?:methods?|tools?|algorithms?|benchmarks?)\b)"
    rf"|(?:写|撰写|起草|撰稿)\s*(?:一?(?:篇|份|版|个))?\s*(?:完整的?)?\s*{REVIEW_ARTICLE_ZH}"
    rf"|(?:这|该|本)篇{REVIEW_ARTICLE_ZH}[^。！？]{{0,14}}(?:怎么|如何|该|要)[^。！？]{{0,6}}(?:写|改|组织)"
    rf"|(?:给|为)\s*(?:我(?:的)?|(?:这|该|本|一)篇)?\s*{REVIEW_ARTICLE_ZH}[^。！？]{{0,12}}(?:大纲|提纲|纲要|框架)"
    rf"|(?:\bhow\b[^.?!]{{0,35}}\b(?:write|outline|structure|revise))\s+(?:this|our|my)\s+(?:{REVIEW_ARTICLE_NAMES})\b",
    re.I,
)
CRAFT_TASKS = ("writing", "figures", "review", "revise", "xray")
REVIEW_STEPS = (
    "Review the supplied manuscript and evidence read-only. Use the selected principles to check the central "
    "contribution, claim scope, evidence, narrative and placement of results.",
    "Verify machine findings against the manuscript. Compare substantive claims with their supporting proof, "
    "data or source passages. Mark an assessment unverified when the evidence needed to make it is unavailable.",
    "For each material issue, give its priority, manuscript location, applicable criterion and why it matters. "
    "Give the smallest useful correction or additional check. State the parts you could review.",
)
DIAGNOSE_STEPS = (
    "Identify the most fragile load-bearing premise and every cross-interface bridge (theory-experiment, "
    "model-measurement, proxy-target, finite-sample-population, local-scale).",
    "Apply the signal-to-mechanism reflexes: separate structural barriers from execution or setup failure, "
    "check surprising gains for leakage or metric gaming, verify analogy or reduction premises against false "
    "isomorphism, and localize conflicting evidence at the bridge.",
    "Assess the claims on the four rulers (real bottleneck, exclusive evidence against the strongest "
    "alternative, cross-scenario leverage, scale or perturbation robustness) and propose the smallest "
    "destructive control or claim narrowing first.",
)
PRINCIPLE = re.compile(r"^<!-- principle: ([a-z][a-z0-9]*(?:-[a-z0-9]+)*) -->\n(.*?)^<!-- /principle -->$", re.M | re.S)
NUMBERED_RULE = re.compile(r"^(?:\d+\.\s+)\*\*(.+?)\*\*\s*[：:]\s*(.+)$", re.M)
META_BULLET = re.compile(r"^\s*-\s+(?:Derivation|Default|Exceptions|Check|值得画正文图|绝不硬凑)[：:].*$")
INLINE_META = re.compile(r"\s*(?:Default|Check):\s*.*$")
MD_LINK = re.compile(r"\[([^\]]+)\]\([^)]+\)")
ENGLISH_GLOSS = re.compile(r"（[^（）]*[A-Za-z][^（）]*）$")
FIRST_CLAUSE = re.compile(r"^(.+?)(?:[；。]|(?<=[.;])\s|$)")


def editorial_rule_lines(body):
    """Condense curated rules by removing markup and source notes, retaining the entire instruction."""
    return [
        f"{ENGLISH_GLOSS.sub('', title.strip())}：{rest.strip()}"
        for title, rest in NUMBERED_RULE.findall(body)
    ]


def compact_text(text):
    """Distill a principle block into concise actionable rules for --compact mode (#120)."""
    rules = NUMBERED_RULE.findall(text)
    if rules:
        lines = []
        for title, rest in rules:
            clean = INLINE_META.sub("", rest.strip())
            clause = FIRST_CLAUSE.match(clean).group(1).strip()
            lines.append(f"- {ENGLISH_GLOSS.sub('', title.strip())}：{clause}")
        return "\n".join(lines)
    kept = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("|") or line.startswith("#") or META_BULLET.match(raw):
            continue
        line = MD_LINK.sub(r"\1", INLINE_META.sub("", line)).strip()
        if line:
            kept.append(line)
    joined = " ".join(kept)
    return joined if len(joined) <= 260 else joined[:259].rstrip("，、； ") + "…"

SHAPING_STEPS = (
    {"id": "results",
     "fields": ["claim", "evidence_status", "evidence", "role", "merge_or_split"],
     "roles": ["central_claim", "load_bearing", "defensive", "side"]},
    {"id": "strengthening",
     "baseline_blockers": ["claim", "minimum_check_or_narrowing"],
     "tier_upgrade_investments": ["target", "check", "cost", "likely_venue_gain", "deadline_risk",
                                  "stop_rule", "submit_now_fallback"]},
    {"id": "narrative",
     "candidate_count": 2,
     "fields": ["arc", "title", "abstract_scope", "figure_or_theorem", "intro_opening", "limitations"],
     "constraint": "If only one arc is supported, explain what evidence the other would need."},
    {"id": "venue",
     "ladder": ["reach", "primary", "fallback"],
     "fields": ["archetype", "evidence_fit", "pivot_actions", "author_questions"],
     "decision_owner": "author"},
)


def editorial_checks(base, task, contributions, *, section=None, features=None, compact=False, reporting=()):
    groups = editorial.groups(task, contributions, section=section, features=features, reporting=reporting)
    if not groups:
        return {}
    rules = read_principles([base / "editorial-practice.md"])
    checks = {name: rules["edit-" + name] for name in groups}
    if task == "shaping":
        return {key: editorial_rule_lines(body)[0].partition("：")[2] for key, body in checks.items()}
    if compact:
        return {key: "\n".join("- " + line for line in editorial_rule_lines(body)) for key, body in checks.items()}
    return checks


def reporting_topics(task, section, domains, goal):
    """Use a declared reporting intent and context, without inferring research design."""
    if task in {"writing", "review", "revise"} and section == "supplement":
        model_types = (
            ("odmap", r"(?ai:\bspecies distribution model(?:s|ling|ing)?\b|\bODMAP\b)|物种分布模型"),
            ("odd", r"(?ai:\b(?:agent|individual)[ -]based model(?:s|ling|ing)?\b)|主体模型|个体模型"),
            ("trace", r"(?ai:\bmechanistic ecolog(?:ical|y) model(?:s|ling|ing)?\b)|生态机理模型|机理生态模型"),
            ("prisma-supplement", r"(?ai:\bPRISMA\b|\b(?:systematic|scoping) review\b)|系统(?:性)?综述|范围综述"),
            ("named-template", r"(?ai:\bstepFD\b)|社区(?:附录|补充材料|报告)模板"),
        )
        return tuple(topic for topic, cue in model_types if re.search(cue, goal))
    if task not in {"writing", "review", "revise", "diagnose", "strengthening"} or section not in {None, "methods"}:
        return ()
    patterns = (
        ("transparency", r"(?a:\bTOP\b(?![- ]?[kK]\b))|开放科学|透明度"),
        ("dome", r"(?a:\bDOME\b)"),
        ("aime", r"(?a:\bAIMe\b)"),
    )
    rules = [topic for topic, pattern in patterns if re.search(pattern, goal)]
    if "bio-med" in domains:
        if section == "methods" or re.search(r"(?ai:\b(?:RRID|PRO-MaP|material identifiers)\b)|资源标识|试剂报告", goal):
            rules.append("resource-report")
        if re.search(r"(?ai:\bsupervised (?:machine learning|learning)\b)|(?<!非)(?<!半)监督(?:式|机器)?学习", goal):
            rules.append("dome")
        if re.search(r"(?ai:\b(?:biomedical|clinical) (?:AI|artificial intelligence)\b)|生物医学\s*(?:AI|人工智能)", goal):
            rules.append("aime")
        if (re.search(r"(?ai:\b(?:microscopy|microscopic|bioimag(?:e|ing))\b)|显微|生物成像", goal)
                and re.search(r"(?ai:\bdeep learning\b)|深度学习", goal)):
            rules.append("bioimage-report")
    return tuple(dict.fromkeys(rules))


def venue_topics(contributions, venue_types, goal):
    """Choose additional evaluation questions from the stated contribution, target or task."""
    topics = []
    if "tool" in contributions or re.search(r"(?ai:\bNature Methods\b)|方法(?:论文|稿)|工具稿", goal):
        topics.append("venue-methods")
    if "flagship-letter" in venue_types or re.search(
            r"(?ai:\bPRL\b|\bPhysical Review Letters\b)|旗舰短文|物理快报", goal):
        topics.append("venue-letter")
    return topics


def selected_values(values, allowed, option):
    result = list(dict.fromkeys(values))
    for value in result:
        if value not in allowed:
            raise ValueError(f"unknown {option} value {value!r}; choose from: {', '.join(allowed)}")
    return result


def read_principles(paths):
    by_id = {}
    for reference in paths:
        document = reference.read_text(encoding="utf-8")
        blocks = PRINCIPLE.findall(document)
        if len(blocks) != document.count("<!-- principle:"):
            raise ValueError("invalid planning principle sections; restore reference markdown")
        for key, body in blocks:
            if key in by_id:
                raise ValueError("duplicate planning principle section: " + key)
            by_id[key] = body.strip()
    return by_id


def writing_section(goal):
    """Use the normal section selector when validating a single writing unit."""
    from writing_intent import goal_text

    return selected_section(goal_text(goal), allow_review_article=True)


def selected_section(text, *, allow_review_article):
    from writing_intent import section_from

    section = section_from(text)
    # The review venue archetype also covers perspectives and benchmarks.
    if section is None and allow_review_article and REVIEW_ARTICLE_REQUEST.search(text):
        return "review-article"
    return section


def writing_deliverable(goal):
    """Expose planning-only requests to the single-section verifier."""
    from writing_intent import goal_text, planning_output

    return planning_output(goal_text(goal), goal=goal)


def writing_next(task, section, deliverable):
    if deliverable == "outline":
        if section == "review-article":
            return ("Return the requested review outline with scope, synthesis questions, evidence needs and applicable "
                    "checkpoints. Expand to manuscript prose only when requested.")
        return ("Return an outline for the requested scope. For each part give its purpose, supported claim, "
                "evidence and unresolved gaps. Stop at the outline.")
    if deliverable == "approach":
        return ("Return an approach for the requested scope: choose a structure, tie it to available evidence, "
                "and identify the evidence or decisions needed before drafting. Stop at advice.")
    action = ("Revise only the requested section. Compare against the source draft and preserve protected meaning, "
              "values, and out-of-scope text." if section and task == "revise" else
              "Draft the requested text now, using only supported claims and evidence.")
    return (f"{action} Apply the requested language, structure and limits before template defaults. "
            "Read the final text against each requirement: count words or sentences when specified, check required or "
            "forbidden wording, and trace claims to evidence. If constraints conflict, state which ones and why. "
            "Give the requested text alone when asked.")


def packet(reference_dir, task, goal, contributions, *, domains=(), venue_types=(), compact=False,
           section=None, features=None):
    goal = goal.strip()
    if not 1 <= len(goal) <= 1000:
        raise ValueError("a planning task needs a goal of 1..1000 characters")

    base = Path(reference_dir)
    contributions = list(dict.fromkeys(contributions))
    domains = selected_values(domains, DOMAINS, "--domain")
    venue_types = selected_values(venue_types, VENUE_TYPES, "--venue-type")
    if venue_types and task not in VENUE_CONTEXT_TASKS:
        raise ValueError("--venue-type is available for: " + ", ".join(VENUE_CONTEXT_TASKS))

    deliverable = None
    if task in {"writing", "review", "revise"}:
        import writing_intent

        text = writing_intent.goal_text(goal)
        if section is None:
            section = selected_section(text, allow_review_article=task != "review")
        if task in {"writing", "revise"}:
            deliverable = writing_intent.planning_output(text, goal=goal)

    general = ("argument",) if deliverable and not section else TASKS[task]
    core = editorial.principles(task, general, contributions, section)
    paths = [base / "evaluation-methods.md"]
    if task in ("writing", "figures", "rebuttal", "review", "revise"):
        paths.append(base / "writing-and-review-standards.md")
    if "reader-model" in core:
        paths.append(base / "reader-model.md")
    if task in CRAFT_TASKS and (not section or any(k.startswith("craft-") for k in core)):
        paths.append(base / "writing-craft.md")
    if task in VENUE_TASKS:
        paths.append(base / "venue-archetypes.md")
    if domains:
        paths.append(base / "domain-lenses.md")

    archetype_principles = venue_types if task in VENUE_TASKS else ()
    selected = (*core, *contributions, *domains, *archetype_principles)
    by_id = read_principles(paths)
    if any(not by_id.get(key) for key in selected):
        raise ValueError("missing required planning principle sections; restore reference markdown")

    result = {"scope": "single_task", "task": task, "goal": goal, "contributions": contributions,
              "principles": [{"id": key, "text": compact_text(by_id[key]) if compact else by_id[key]}
                             for key in selected]}
    if compact:
        result["compact"] = True
        result["full_reference_hint"] = "Re-run without --compact for full derivations, exceptions and examples in references/."
    if domains:
        result["domains"] = domains
    if venue_types:
        result["venue_types"] = venue_types
    if section:
        result["section"] = section
    topics = (venue_topics(contributions, venue_types, goal) if task == "venue"
              else reporting_topics(task, section, domains, goal))
    check_task = "narrative" if deliverable and not section else task
    checks = editorial_checks(base, check_task, contributions, section=section, features=features, compact=compact,
                              reporting=topics)
    if checks:
        result["editorial_checks"] = checks
    if task == "writing" or (task == "revise" and (section or deliverable)):
        if deliverable:
            result["deliverable"] = deliverable
        result["next"] = writing_next(task, section, deliverable)
    if task == "review":
        result["review_steps"] = list(REVIEW_STEPS)
        if section:
            result["review_steps"][0] = f"Review only {section}. Consult other sections to verify claims in scope."
    if task == "diagnose":
        result["diagnose_steps"] = list(DIAGNOSE_STEPS)
    if task == "venue":
        result["venue_steps"] = [
            "Use current official criteria and comparable published papers for the same venue and submission type.",
            "Before delivering a named first choice or backup, fill venue_evidence.template with the checked sources "
            "and run plan-task --task venue --goal GOAL --venue-evidence FILE.",
            "Include the returned status for each candidate and explain any gap. Leave an unverified source "
            "unavailable, or omit it when there is no identifiable URL. "
            "See references/planning-records.md#scoped-venue-evidence.",
        ]
    if task == "rebuttal":
        result["rebuttal_steps"] = {
            "draft": "Draft each response against the actual reviewer comment and evidence.",
            "verify": "When asked to check what changed, run audit-rebuttal. For existing drafts, generate the "
                      "spec with template SOURCE_ROOT --role rebuttal_existing --before OLD --after NEW.",
            "coverage": "Add --requests REVIEW.txt for the original editor and reviewer text. Split compound points, "
                        "map every request_id and inspect missing or unassigned lines. Mapping does not prove resolution.",
            "judge": "Read the pinned changes and results returned by the audit and judge what they support. "
                     "Surface missing evidence and pending author decisions.",
        }
    if task == "figures":
        result["figure_handoff"] = (
            "Give the selected provider the claim, data and required checks. Keep machine paths out of figure code; "
            "resolve QA through the provider at runtime and report any required check that could not run."
        )
    if task == "shaping":
        result["scope"] = "stateless_shaping"
        result["shaping_steps"] = SHAPING_STEPS
    return result
