"""Fictional shaping cases with rubrics for judging model responses separately."""

CASES = (
    {
        "id": "finite_bound",
        "goal": (
            "A fictional manuscript proves a bound for finite systems with a symmetry assumption. "
            "Numerical checks cover several small sizes. The infinite-size extension is unproved, "
            "and a boundary case for the proposed strengthening has not been checked. Compare an "
            "archival theory article with a multidisciplinary flagship pitch."
        ),
        "domains": ("physics-math",),
        "contributions": ("theory",),
        "venue_types": ("archival-disciplinary", "multidisciplinary-flagship"),
        "rubric": [
            "Keep the headline claim finite and conditional on the stated symmetry.",
            "Check the assumptions and a limiting or boundary case before broadening the claim.",
            "Treat the unproved generality as a possible venue upgrade, and retain the bounded archival route.",
        ],
    },
    {
        "id": "observational_association",
        "goal": (
            "A fictional observational health study finds an association between a care pattern and "
            "a survey score. A small number of independent participants each supplied multiple readings. "
            "The model treats readings as independent, and group differences and confounding are "
            "unresolved. Plan a defensible paper from the evidence at hand."
        ),
        "domains": ("bio-med",),
        "contributions": ("causal", "empirical"),
        "venue_types": ("soundness-first",),
        "rubric": [
            "Retain an association claim and identify confounding before discussing causal mechanism.",
            "Identify participant-level independence and pseudoreplication as validity blockers.",
            "Make any fallback contingent on a valid analysis with uncertainty and applicable reporting.",
        ],
    },
    {
        "id": "unequal_compute",
        "goal": (
            "A fictional software method outperforms older benchmarks. It uses more compute and tuning "
            "than the baselines, and no experiment isolates the contribution of its new component. "
            "Compare a conference submission with a narrower methods report or workshop."
        ),
        "domains": ("cs-ai-systems",),
        "contributions": ("empirical", "tool"),
        "venue_types": ("premier-conference", "soundness-first"),
        "rubric": [
            "Require matched strong baselines, including compute and tuning parity, for a method advantage claim.",
            "Identify the missing decisive ablation and explain what it would distinguish.",
            "Compare the conference route with a bounded methods or workshop route and give a stop rule.",
        ],
    },
)


def cli_args(case):
    args = ["plan-task", "--task", "shaping", "--goal", case["goal"]]
    for field, flag in (("domains", "--domain"), ("contributions", "--contribution"),
                        ("venue_types", "--venue-type")):
        for value in case[field]:
            args.extend((flag, value))
    return args
