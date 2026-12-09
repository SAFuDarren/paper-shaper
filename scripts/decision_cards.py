"""Keep, move or drop decisions: three boundary questions and decision cards (#91).

An item is contested when its drawer is not ``main`` or the agent proposes a change (``add`` or
``remove``). A contested item answers the three boundary questions with an enum and a one-line
reason, and carries a card: recommendation, rule, trade-off and two or three options for the author.
Placements in ``main`` with no proposed change need no new fields. Option IDs, the recommended
flag, the author choices and the wording form are derived here, never written by hand.
Questions, enums, drawers and limits live in config/decision-cards.json. Standard library only.
"""
import json
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parents[1] / "config" / "decision-cards.json"
_CONFIG = {}


def config():
    """Read config/decision-cards.json once, on first use, so an incomplete installation fails cleanly."""
    if not _CONFIG:
        _CONFIG.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig")))
    return _CONFIG


def questions():
    return tuple(config()["questions"])
CHOICE_PREFIX = "card:"
FIX = "; see references/writing-craft.md, Decision cards"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def drawer(value):
    """Placement drawer for a recommendation value (``drop`` means ``omit``); None when unknown."""
    if not isinstance(value, str):
        return None
    mapped = config()["recommendations"]
    return mapped.get(value) or (value if value in mapped.values() else None)


def line(value, limit=None):
    limit = limit or config()["line_max_chars"]
    return isinstance(value, str) and bool(value.strip()) and "\n" not in value and len(value) <= limit


def contested(entry):
    return isinstance(entry, dict) and (entry.get("where") != "main" or entry.get("change") is not None)


def wording_form(entry, values):
    """The venue convention that sets where the card's calibration or fallback wording goes."""
    boundary = entry.get("boundary") or {}
    kind = "extension" if (boundary.get("extension") or {}).get("answer") == "yes" else "default"
    key = config()["wording_forms"][kind]
    return {"key": key, "value": (values or {}).get(key)}


def answers(entry, label):
    boundary = entry.get("boundary")
    require(isinstance(boundary, dict) and set(boundary) == set(questions()),
            f"{label}: contested item needs boundary.required, boundary.extension and boundary.self_defeating, "
            f"each {{answer: yes|no|n/a, reason: one line}}" + FIX)
    found = {}
    for key in questions():
        row = boundary[key]
        require(isinstance(row, dict) and row.get("answer") in config()["answers"],
                f"{label}: boundary.{key}.answer must be one of {', '.join(config()['answers'])}")
        require(line(row.get("reason")),
                f"{label}: boundary.{key}.reason must be one line of at most {config()['line_max_chars']} characters")
        found[key] = row["answer"]
    return found


def route(entry, found, label):
    """Apply the anti-inertia rule and route the drawer by the first question answered yes."""
    where = entry["where"]
    if entry.get("change") == "add" and where == "main":
        require(found["required"] == "yes",
                f"{label}: an addition to the main text must cite question 1: set boundary.required to yes with the "
                "claim, step or reproduction it protects; otherwise record it as an extension "
                "(boundary.extension yes) and move it to reserve")
    for key in questions():
        if found[key] == "yes":
            question = config()["questions"][key]
            require(where in question["allowed"],
                    f"{label}: question {question['number']} ({key}) is yes, so where must be one of "
                    f"{', '.join(question['allowed'])}, not {where}. {question['if_yes']}")
            return


def card_options(card):
    """Author options with derived A/B/C IDs and the recommended flag."""
    rec = drawer(card.get("recommendation"))
    return [{"id": oid, "where": drawer(option.get("where")), "label": option.get("label"),
             "recommended": drawer(option.get("where")) == rec}
            for oid, option in zip(config()["option_ids"], card.get("options") or []) if isinstance(option, dict)]


def check_card(entry, label, values):
    card = entry.get("card")
    require(isinstance(card, dict),
            f"{label}: contested item needs card {{recommendation, rule, tradeoff, options}}" + FIX)
    names = ", ".join(config()["recommendations"])
    require(drawer(card.get("recommendation")) is not None, f"{label}: card.recommendation must be one of {names}")
    require(drawer(card["recommendation"]) == entry["where"],
            f"{label}: card.recommendation ({card['recommendation']}) must match where ({entry['where']}); "
            "record the recommended drawer in where and the others as options")
    require(line(card.get("rule")), f"{label}: card.rule names the question or principle that applies, in one line")
    tradeoff = card.get("tradeoff")
    require(isinstance(tradeoff, dict) and all(line(tradeoff.get(k)) for k in ("benefit", "risk", "wording")),
            f"{label}: card.tradeoff needs one-line benefit, risk and wording (the calibration or fallback sentence)")
    if "wording_form" in tradeoff:
        expected = wording_form(entry, values)
        require(tradeoff["wording_form"] == expected,
                f"{label}: card.tradeoff.wording_form is derived from venue conventions; delete it or set it to "
                + json.dumps(expected))
    options = card.get("options")
    limit = len(config()["option_ids"])
    require(isinstance(options, list) and config()["min_options"] <= len(options) <= limit
            and all(isinstance(o, dict) for o in options),
            f"{label}: card.options needs {config()['min_options']} to {limit} options {{where, label}}; "
            "IDs A/B/C are assigned in order")
    for index, option in enumerate(options):
        require(option.get("id") in (None, config()["option_ids"][index]),
                f"{label}: option IDs are derived from the order; delete card.options[{index}].id")
        require(drawer(option.get("where")) is not None and line(option.get("label")),
                f"{label}: card.options[{index}] needs where (one of {names}) and a one-line label")
    derived = card_options(card)
    require(len({o["where"] for o in derived}) == len(derived), f"{label}: card options must name different drawers")
    require(sum(o["recommended"] for o in derived) == 1,
            f"{label}: exactly one card option must be the recommended drawer ({card['recommendation']})")


def check_entry(entry, label, values=None):
    """Validate the boundary answers and card of one placement or revision item."""
    require(isinstance(entry, dict), label + ": must be an object")
    change = entry.get("change")
    require(change is None or change in config()["changes"],
            f"{label}: change must be one of {', '.join(config()['changes'])}; omit it when nothing is proposed")
    require(change != "remove" or entry.get("where") != "main",
            f"{label}: a proposed removal cannot stay in main; set where to the drawer the card recommends")
    if not contested(entry):
        if entry.get("boundary") is None and entry.get("card") is None:
            return
        label += " (main, no proposed change: fill these fields or delete boundary and card)"
    found = answers(entry, label)
    route(entry, found, label)
    check_card(entry, label, values)


def validate_mainlines(data, values=None):
    """Check every placement in R04 mainline_options paper plans; legacy gating is the caller's."""
    for option in (data or {}).get("options") or []:
        plan = option.get("paper_plan") if isinstance(option, dict) else None
        for entry in (plan or {}).get("placements") or []:
            check_entry(entry, f"{option.get('id')}/{entry.get('claim_id')}", values)


def cards(data):
    """(option ID, placement) for every placement that carries a card."""
    return [(option["id"], entry) for option in (data or {}).get("options") or []
            for entry in ((option.get("paper_plan") or {}).get("placements") or [])
            if isinstance(entry, dict) and isinstance(entry.get("card"), dict)]


def choice_id(option_id, claim_id, single):
    return CHOICE_PREFIX + (claim_id if single else option_id + ":" + claim_id)


def choices(data):
    """Author choices derived from the cards; each has one recommended option."""
    single = len((data or {}).get("options") or []) <= 1
    out = []
    for oid, entry in cards(data):
        card = entry["card"]
        label = config()["drawer_labels"][drawer(card["recommendation"])]
        prompt = f"Where should {entry['claim_id']} go? Recommended: {label} ({card['rule']})"
        if not single:
            prompt = f"[{oid}] " + prompt
        out.append({"id": choice_id(oid, entry["claim_id"], single), "prompt": prompt,
                    "options": [{"id": o["id"], "label": f"{config()['drawer_labels'][o['where']]}: {o['label']}",
                                 **({"recommended": True} if o["recommended"] else {})}
                                for o in card_options(card)]})
    return out


def attach_choices(result, data):
    """Replace any card choices in a result manifest with the ones derived from DATA."""
    kept = [c for c in result.get("choices") or [] if not (isinstance(c, dict) and is_card(c))]
    result["choices"] = kept + choices(data)
    return result


def is_card(choice):
    return str(choice.get("id", "")).rpartition(".")[2].startswith(CHOICE_PREFIX)


def default_option(choice):
    """The option an unanswered card takes: its recommendation. None for every other decision."""
    if not is_card(choice):
        return None
    marked = [o["id"] for o in choice.get("options") or [] if o.get("recommended") is True]
    return marked[0] if len(marked) == 1 else None


def render(data, values=None):
    """Author view of the cards as Markdown, or an empty string when nothing is contested."""
    found = cards(data)
    if not found:
        return ""
    from review_render import cell  # escapes record text for Markdown
    several = len((data or {}).get("options") or []) > 1
    lines = ["## Decision cards", "",
             "Each card is a choice. An unanswered card keeps its recommended option; choosing another option "
             "redoes the work built on the recommendation.", ""]
    for oid, entry in found:
        card, form = entry["card"], wording_form(entry, values)
        head = f"### {cell(entry['claim_id'])}" + (f" (manuscript option {cell(oid)})" if several else "")
        lines.extend((head, "", f"- Recommendation: **{config()['drawer_labels'][drawer(card['recommendation'])]}**"
                      f" — {cell(card['rule'])}"))
        for key in questions():
            row = (entry.get("boundary") or {}).get(key) or {}
            lines.append(f"- {config()['questions'][key]['label']}: {cell(row.get('answer'))} — {cell(row.get('reason'))}")
        trade = card["tradeoff"]
        lines.extend((f"- If cut: gains {cell(trade['benefit'])}; risks {cell(trade['risk'])}",
                      f"- Wording ({form['key']}: {cell(form['value'])}): {cell(trade['wording'])}"))
        lines.extend(f"- {o['id']}. {config()['drawer_labels'][o['where']]}: {cell(o['label'])}"
                     + (" **(recommended)**" if o["recommended"] else "") for o in card_options(card))
        lines.append("")
    return "\n".join(lines) + "\n"


def blank_card():
    blank = {"answer": None, "reason": None}
    return {"boundary": {key: dict(blank) for key in questions()},
            "card": {"recommendation": None, "rule": None,
                     "tradeoff": {"benefit": None, "risk": None, "wording": None},
                     "options": [{"where": None, "label": None} for _ in config()["option_ids"]]}}


def skeleton_placements(research, focus):
    """R04 placements for every mapped claim: card skeletons where the item is detectably contested.

    A claim outside the author's focus, or with a contested status, is contested; others start in main.
    """
    focused = {cid for row in (focus or {}).get("selected") or [] for cid in row.get("claim_ids") or []}
    rows = []
    for claim in (research or {}).get("claims") or []:
        cid = claim.get("id")
        if cid in focused and claim.get("status") not in config()["contested_statuses"]:
            rows.append({"claim_id": cid, "where": "main", "reason": None})
        else:
            rows.append({"claim_id": cid, "where": None, "reason": None, **blank_card()})
    return rows


def prepare_mainlines(content, research, focus):
    """Fill the mainline_options starter's placements from the research map (#91)."""
    rows = skeleton_placements(research, focus)
    if rows:
        for option in content.get("options") or []:
            option["paper_plan"]["placements"] = json.loads(json.dumps(rows))
    return content


def plan_items(data, values=None):
    """revise-draft pass-1 entries for a decisions file of proposed skeleton changes."""
    require(isinstance(data, dict) and data.get("version") == "1" and isinstance(data.get("items"), list),
            "decisions file needs version 1 and an items list of {item, where, change?, boundary, card}")
    out = []
    for index, entry in enumerate(data["items"]):
        label = f"decisions.items[{index}]"
        require(isinstance(entry, dict) and line(entry.get("item")), label + ": item names the material in one line")
        require(drawer(entry.get("where")) is not None,
                f"{label}: where must be one of {', '.join(config()['recommendations'])}")
        entry = {**entry, "where": drawer(entry["where"])}
        label = f"{label} ({entry['item']})"
        check_entry(entry, label, values)
        row = {"check_id": "decision:placement", "severity": "decision",
               "location": entry.get("location") or entry["item"],
               "message": f"{entry['item']}: keep in {entry['where']}" + (f" ({entry['change']})" if entry.get("change") else "")}
        if contested(entry):
            row["decision_card"] = {**entry["card"], "options": card_options(entry["card"]),
                                    "wording_form": wording_form(entry, values),
                                    "boundary": entry["boundary"]}
        out.append(row)
    return out


def packet_guide():
    """Compact R04 packet guidance under craft_contract 2."""
    return {"when": "a placement other than main, or a change (add|remove) the agent proposes",
            "questions": {k: v["prompt"] for k, v in config()["questions"].items()},
            "fields": "boundary.{required,extension,self_defeating}={answer: yes|no|n/a, reason}; card={recommendation, "
                      "rule, tradeoff{benefit,risk,wording}, options[{where,label}] x2-3}",
            "rule": "adding to main needs question 1 = yes; else it is an extension and goes to reserve",
            "reference": "references/writing-craft.md#decision-cards"}
