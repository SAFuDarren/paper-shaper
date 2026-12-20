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
CRAFT_TASKS = ("writing", "figures", "review", "revise", "xray")
REPAIR_CHECK = (
    "先判是否需要改。按原文顺序走到推断处，只用此处和上文的信息实际复算或复述。"
    "能得到原结论，就保留现有顺序和解释，后文给原理、前文给可独立读懂的结果是合理的。"
    "若不能，指出缺哪项信息、首次用在哪里、导致什么误读。能就地补一句就不搬段。"
    "无实质问题时说明核对结果，结束，不另写一版。可选优化单列。"
)
SEMANTIC_READBACK = (
    "Check meaning at first use. Allow clear previews. For literal dependencies or protected wording use "
    "check-edit --readback (references/manuscript-audit.md). Reread the smallest authorized change against "
    "the original motivation, comparison rationale, evidence and constraints. Mark missing evidence unverified."
)
REVIEW_STEPS = (
    "Review the requested scope read-only. Reconstruct the central claim and conditions.",
    REPAIR_CHECK,
    SEMANTIC_READBACK,
    "Try to refute each finding from the text and sources. Verify scan candidates. Prioritize supported gaps "
    "with their location, consequence and smallest remedy. A review may have no material findings. State limits.",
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
    if len(joined) <= 260:
        return joined
    # Keep complete sentences when a source note or another point would be cut in half.
    boundary = joined.rfind("。", 0, 260)
    return joined[:boundary + 1] if boundary >= 120 else joined[:259].rstrip("，、； ") + "…"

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
    if compact:
        return {key: "\n".join("- " + line for line in editorial_rule_lines(body)) for key, body in checks.items()}
    return checks


def reporting_topics(task, section, domains, goal, *, features=()):
    """Call the reporting selector only for a planning or readback request."""
    from reporting_applicability import topics

    return topics(task, section, domains, goal, features=features)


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
    from research_intent import discussion_context
    from writing_intent import review_article_requested, section_from

    section = section_from(text)
    if section is None and discussion_context(text):
        return "discussion"
    # The review venue archetype also covers perspectives and benchmarks.
    if section is None and allow_review_article and review_article_requested(text):
        return "review-article"
    return section


def scoped_writing_deliverable(text, goal, section):
    from research_intent import consensus_question
    from writing_intent import planning_output

    deliverable = planning_output(text, goal=goal)
    if deliverable is None and section == "discussion" and consensus_question(goal):
        return "approach"
    return deliverable


def writing_deliverable(goal, *, section=None):
    """Expose the same planning-only decisions to the single-section verifier."""
    from writing_intent import goal_text

    text = goal_text(goal)
    return scoped_writing_deliverable(text, goal, section or selected_section(text, allow_review_article=True))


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
    action = ("If the section already meets the request, return it unchanged. Otherwise make only the needed "
              "changes within that section and preserve protected meaning, values, and out-of-scope text."
              if section and task == "revise" else
              "Draft the requested text now, using only supported claims and evidence.")
    return (f"{action} Apply the requested language, structure and limits before template defaults. "
            "Read the final text against each requirement: count words or sentences when specified, check required or "
            "forbidden wording, and trace claims to evidence. If constraints conflict, state which ones and why. "
            "Give the requested text alone when asked.")


def packet(reference_dir, task, goal, contributions, *, domains=(), venue_types=(), compact=False,
           section=None, features=None, inferred=()):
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
    sections = ()
    if task in {"writing", "review", "revise"}:
        import writing_intent

        text = writing_intent.goal_text(goal)
        if section is None:
            section = selected_section(text, allow_review_article=task != "review")
        if task in {"writing", "revise"}:
            deliverable = scoped_writing_deliverable(text, goal, section)
            if section is None and writing_intent.frontmatter_requested(text):
                sections = ("title", "abstract")

    import research_intent

    editorial_request = task in {"review", "revise"}
    research = research_intent.topics(task, text if editorial_request else goal, section=section)
    conditional = task == "revise" and not deliverable and writing_intent.CONDITIONAL_EDIT.search(text)
    organization = (editorial_request and not (section or deliverable) and research == ("story",)
                    and not writing_intent.COMPREHENSIVE_REVIEW.search(text))
    early = research_intent.early_shaping(task, goal, research)
    if (inferred and not contributions and not (organization or early or deliverable or sections)
            and task in {"review", "revise"} and section in {None, "methods", "proof", "results", "discussion"}):
        contributions = [k for k in inferred if section != "proof" or k == "theory"]
    check_task = "contribution" if early else "narrative" if deliverable and not section else task
    general = ("argument",) if deliverable and not section else TASKS["contribution" if early else task]
    if organization:
        check_task = "organization"
        general = ("argument", "narrative", "reader-model")
    core = tuple(dict.fromkeys(key for unit in sections or (section,)
                               for key in editorial.principles(task, general, contributions, unit)))
    paths = [base / "evaluation-methods.md"]
    if task in ("writing", "figures", "rebuttal", "review", "revise"):
        paths.append(base / "writing-and-review-standards.md")
    if "reader-model" in core:
        paths.append(base / "reader-model.md")
    if task in CRAFT_TASKS and (not (section or sections) or any(k.startswith("craft-") for k in core)):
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

    result = {"scope": "single_task", "task": task, "goal": goal, "contributions": contributions}
    if task == "review":
        result["review_steps"] = list(REVIEW_STEPS)
        if section:
            result["review_steps"][0] = (
                f"Review only {section}, read-only. Consult other sections to verify claims in scope."
            )
        elif organization:
            result["review_steps"][0] = "Review the requested organization read-only. Follow the text and its evidence."
    if conditional:
        result["repair_check"] = REPAIR_CHECK
    if task in {"writing", "revise"} and not (deliverable or section in {"title", "abstract", "caption"}):
        result["writer_review"] = SEMANTIC_READBACK
    result["principles"] = [{"id": key, "text": compact_text(by_id[key]) if compact else by_id[key]}
                            for key in selected]
    if compact:
        result["compact"] = True
        result["full_reference_hint"] = "Re-run without --compact for full derivations, exceptions and examples in references/."
    if domains:
        result["domains"] = domains
    if venue_types:
        result["venue_types"] = venue_types
    if section:
        result["section"] = section
    if sections:
        result["sections"] = list(sections)
    topics = (venue_topics(contributions, venue_types, goal) if task == "venue"
              else reporting_topics(task, section, domains, goal, features=features or ()))
    research_checks = research
    if "transfer" in research and "proof" in editorial.groups(check_task, contributions, section=section,
                                                               features=features):
        research_checks = tuple(key for key in research if key != "transfer")
    checks = {}
    for unit in sections or (section,):
        checks.update(editorial_checks(
            base, check_task, contributions, section=unit, features=features, compact=compact,
            reporting=(*topics, *research_checks) if not sections else (),
        ))
    if checks:
        result["editorial_checks"] = checks
    if research and research != ("story",):
        result["research_next"] = research_intent.next_step(research)
    if task == "writing" or (task == "revise" and (section or deliverable)):
        if deliverable:
            result["deliverable"] = deliverable
        if deliverable == "approach" and section == "discussion" and "evidence-scope" in research:
            result["next"] = ("Answer the evidence-scope question using the recorded results. Give bounded example "
                              "wording if it helps clarify the distinction. Stop at advice.")
        else:
            result["next"] = writing_next(task, section, deliverable)
        if sections:
            result["next"] += (" Check each requested unit against its own requirements. For file verification, "
                               "select one section and supply that section's text.")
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
    if task == "shaping" and not early:
        result["scope"] = "stateless_shaping"
        result["shaping_steps"] = SHAPING_STEPS
    return result
