"""Synthetic first-draft regressions for previously unregistered findings (#128)."""

import json
import unittest

import test_first_draft as fixtures
from test_draft_reporting import checked_rows


METHOD = ("The fixed-window fixture uses deterministic paired input, fixed code revision "
          "and a stated rate comparison over the supplied cases.")
PAPER = fixtures.PAPER.replace(r"\section{Conclusion}", r"\section{Discussion}").replace(
    r"\section{A fixed window controls drift}",
    "\\section{Methods}\n" + METHOD + "\n\n" + r"\section{A fixed window controls drift}")
DISCUSSION = r"\section{Discussion}"
ABSTRACT = r"\end{abstract}"
END = r"\end{document}"
UNREGISTERED = "A separate experiment on 240 additional cases reduced the error by 37 percent."


class DraftResults(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.FirstDraft()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.brief = self.fixture.brief()

    def scan(self, text, *, brief=None, compact=True):
        self.fixture.paper.write_text(text, encoding="utf-8")
        return self.fixture.check(brief or self.brief, "--entry", "preview.tex", *(["--compact"] if compact else []))

    def review(self, packet, *, brief=None, checks=None, code=0):
        record = packet["readback_template"].copy()
        record["readings"]["skim_path"].update(problem="Error", claim="Fixed only", evidence="Theorem",
                                               matches_l0=True, quoted_passages=["fixed distribution"])
        for row in record["judgments"]:
            row.update(support="supported", reason="The pinned synthetic source supports the listed finding.")
        if "reporting_checks" in record:
            record["reporting_checks"] = checked_rows(packet, METHOD)
        if checks is None:
            record.pop("result_checks", None)
        else:
            record["result_checks"] = checks
        path = self.fixture.root / "reading.json"
        path.write_text(json.dumps(record), encoding="utf-8")
        return self.fixture.check(brief or self.brief, "--entry", "preview.tex", "--readback", path,
                                  "--compact", code=code)

    def test_identifies_an_unregistered_result_in_each_supported_section(self):
        for marker, region, sentence in (
            (END, "discussion", UNREGISTERED),
            (END, "discussion", r"Our accuracy was 97.5\% on a second cohort."),
            (END, "discussion", r"Our accuracy was $92.2\%$ on shifted data."),
            (END, "discussion", r"新实验的平均准确率为93.6\%。"),
            (END, "discussion", "在另一组合成试验中，误差降至0.012。"),
            (END, "discussion", "The error dropped to 0.012 on a held-out test."),
            (END, "discussion", r"We observed an accuracy of 97.5\% in the follow-up."),
            (END, "discussion", "In additional trials, the ordering of the two estimators reversed."),
            (END, "discussion", "Our experiments show that the effect changes sign."),
            (END, "discussion", "A follow-up experiment showed the opposite effect."),
            (END, "discussion", "在另一批样本中，我们发现两组的排序相反。"),
            (END, "discussion", "在额外240个样本上，我们将误差降低了37" + r"\%" + "。"),
            (ABSTRACT, "abstract", r"The model achieved 97.5\% accuracy on a new cohort."),
        ):
            text = PAPER.replace(marker, sentence + "\n" + marker)
            with self.subTest(section=region, sentence=sentence):
                outcome = self.scan(text)
                candidate, = outcome["quantitative_results"]["candidates"]
                self.assertEqual(candidate["section"], region)
                self.assertEqual(candidate["kind"], "qualitative" if not any(char.isdigit() for char in sentence) else "quantitative")
                self.assertEqual(candidate["path"], "preview.tex")
                self.assertEqual(candidate["line"], text.splitlines().index(sentence) + 1)
                self.assertEqual(outcome["action"], "revise")
                self.assertEqual(self.scan(text, compact=False)["quantitative_results"], outcome["quantitative_results"])
                self.assertEqual(self.review(outcome)["action"], "revise")
                self.assertFalse(self.review(outcome)["approved"])

    def test_nested_discussion_included_files_and_ordinary_quantities(self):
        discussion = self.fixture.root / "discussion.tex"
        discussion.write_text(r"\subsection{Experiments}" + "\n" + UNREGISTERED + "\n", encoding="utf-8")
        text = PAPER.replace(END, r"\input{discussion}" + "\n" + END)
        out = self.scan(text)
        self.assertEqual(out["quantitative_results"]["candidates"][0]["path"], "discussion.tex")
        self.assertEqual(out["quantitative_results"]["candidates"][0]["line"], 2)
        self.assertEqual(out["action"], "revise")
        for context in (
            "We used 240 additional cases in the protocol.",
            "A sample of 240 cases was examined.",
            "The synthetic trials fixed the input count at 240 cases.",
            "An accuracy check used 240 validation cases.",
            "If the ordering reverses in future tests, the expected gains would be conditional.",
            "The sample size was chosen to minimize the risk of error.",
            "A risk of measurement error exists in all experiments.",
            "In future experiments, we will test whether the ranking reverses.",
            "We measured the error across 20 runs.",
            "In a trial of 100 queries we measured the time needed for each request.",
            r"An earlier study achieved 37\% accuracy \cite{prior}.",
            r"We expect the error to fall by 37\% under a future operating condition.",
        ):
            with self.subTest(context=context):
                value = PAPER.replace(END, context + "\n" + END)
                if r"\cite" in context:
                    (self.fixture.root / "refs.bib").write_text("@article{prior, title={Synthetic citation}, author={M. Example}, year={2025}}\n",
                                                                 encoding="utf-8")
                    value = value.replace(END, r"\bibliography{refs}" + "\n" + END)
                repaired = self.scan(value)
                self.assertEqual(repaired["quantitative_results"]["candidates"], [])
                self.assertEqual(self.review(repaired)["action"], "deliver_preview")

    def test_restating_a_registered_main_result_requires_evidence_and_matching_values(self):
        paper = PAPER.replace(DISCUSSION, UNREGISTERED + "\n\n" + DISCUSSION)
        paper = paper.replace(END, r"We reduced the error by 37\% across 240 further cases." + "\n" + END)
        before = self.scan(paper)
        hold, = before["quantitative_results"]["candidates"]
        ungrounded = {"id": hold["id"], "disposition": "restatement", "claim": "bound", "basis": "The same numbers."}
        self.assertIn("supported claim", self.review(before, checks=[ungrounded], code=2)["error"])
        self.fixture.notes.write_text("Only a fixed distribution gives zero drift.\n"
                                     "On 240 test cases the error fell by 37 percent.\n", encoding="utf-8")
        brief = self.brief
        brief["sources"] = self.fixture.cli("--source", self.fixture.notes.name)["template"]["sources"]
        brief["claims"].append({
            "id": "experiment", "kind": "empirical", "statement": UNREGISTERED,
            "scope": "Additional cases", "warrant": "Errors from controlled paired comparisons.",
            "challenge": "The cases may be specific to this cohort.", "depends_on": [],
            "evidence": [{"path": self.fixture.notes.name, "start": 2, "end": 2}],
        })
        repair = self.scan(paper, brief=brief)
        candidate, = repair["quantitative_results"]["candidates"]
        self.assertEqual(candidate["compatible_claims"], ["experiment"])
        grounded = {**ungrounded, "id": candidate["id"], "claim": "experiment",
                    "basis": "This repeats the result of the same study in the preceding main-text section."}
        self.assertEqual(self.review(repair, brief=brief, checks=[grounded])["action"], "deliver_preview")
        self.fixture.paper.write_text(paper.replace("further cases", "independent cases"), encoding="utf-8")
        self.assertIn("stale", self.review(repair, brief=brief, checks=[grounded], code=2)["error"])

    def test_implications_and_qualitative_claims_before_preview(self):
        paper = PAPER.replace(r"\section{Discussion}", r"\section{Practical implications}")
        sentence = "In the second trial, we observed that the ranking flipped."
        found = self.scan(paper.replace(END, sentence + "\n" + END))
        item, = found["quantitative_results"]["candidates"]
        self.assertEqual((item["section"], item["kind"]), ("discussion", "qualitative"))
        self.assertEqual(self.review(found)["action"], "revise")

        established = "The ranking reversed on the second trial."
        registered = paper.replace(r"\section{Practical implications}", established + "\n\n" +
                                  r"\section{Practical implications}").replace(END, sentence + "\n" + END)
        self.brief["claims"].append({
            "id": "ranking", "kind": "theory", "statement": established,
            "scope": "Second trial", "warrant": "Synthetic ordering comparison.",
            "challenge": "Other trials need separate support.",
            "evidence": [{"path": self.fixture.notes.name, "start": 1, "end": 1}],
        })
        after = self.scan(registered)
        compatible, = after["quantitative_results"]["candidates"]
        self.assertEqual(compatible["compatible_claims"], ["ranking"])
        item_review = {"id": compatible["id"], "disposition": "restatement", "claim": "ranking",
                       "basis": "The second trial and reversal correspond to the same preceding result."}
        self.assertEqual(self.review(after, checks=[item_review])["action"], "deliver_preview")

    def test_explicit_section_role_extends_review_beyond_standard_headings(self):
        section = r"\section{What this means for deployment}"
        paper = PAPER.replace(DISCUSSION, section)
        text = paper.replace(END, "A follow-up experiment showed the opposite effect.\n" + END)
        old = self.scan(text)
        self.assertEqual(old["quantitative_results"]["candidates"], [])
        self.brief["late_sections"] = [{"path": "preview.tex", "title": "What this means for deployment"}]
        scoped = self.scan(text)
        item, = scoped["quantitative_results"]["candidates"]
        self.assertEqual(item["kind"], "qualitative")
        self.assertEqual(self.review(scoped)["action"], "revise")
        self.brief["late_sections"][0]["title"] = "A draft heading no longer present"
        bad = self.fixture.check(self.brief, "--entry", "preview.tex", "--compact", code=2)
        self.assertIn("current main-text section titles", bad["error"])

    def test_opposite_direction_with_same_numbers_cannot_be_cleared_as_a_restatement(self):
        orig = r"The error declined by 37\% in the controlled trial."
        reversed_claim = r"The error increased by 37\% in the controlled trial."
        study = PAPER.replace(DISCUSSION, orig + "\n\n" + DISCUSSION)
        self.brief["claims"].append({
            "id": "change", "kind": "theory", "statement": orig,
            "scope": "Controlled trial", "warrant": "Same registered case.",
            "challenge": "Shifted datasets.",
            "evidence": [{"path": self.fixture.notes.name, "start": 1, "end": 1}],
        })
        result = self.scan(study.replace(END, reversed_claim + "\n" + END))
        item, = result["quantitative_results"]["candidates"]
        self.assertEqual(item["compatible_claims"], [])
        status = self.review(result, checks=[{"id": item["id"], "disposition": "restatement",
                                              "claim": "change", "basis": "The number is the same."}], code=2)
        self.assertIn("compatible results", status["error"])

    def test_measurement_assignments_and_replication_are_findings(self):
        for sentence, kind in (
            ("Our test returned a p-value of 0.012.", "quantitative"),
            (r"Our rank test returned $P \leq 0.01$.", "quantitative"),
            (r"We found a group difference ($p<.05$).", "quantitative"),
            ("An independent study revealed a significant association (p = 0.013).", "quantitative"),
            ("New measurements showed a sensitivity of 0.89.", "quantitative"),
            ("The estimated odds ratio was 2.4.", "quantitative"),
            ("The analysis returned Cohen's d = -0.61.", "quantitative"),
            ("The test returned t(12)=2.4.", "quantitative"),
            ("实际检验显示p值小于0.01。", "quantitative"),
            ("We confirmed the effect in a second cohort.", "qualitative"),
            ("We did not reproduce the result on an independent dataset.", "qualitative"),
            ("We failed to reproduce this result in an independent sample.", "qualitative"),
        ):
            with self.subTest(sentence=sentence):
                packet = self.scan(PAPER.replace(END, sentence + "\n" + END))
                item, = packet["quantitative_results"]["candidates"]
                self.assertEqual(item["kind"], kind)
                self.assertEqual(self.review(packet)["action"], "revise")

    def test_plans_design_thresholds_and_attributed_prior_studies_are_not_new_findings(self):
        text = (
            r"We prespecified $p < 0.05$ as the significance threshold." "\n"
            r"We will record a sensitivity of 0.89 in a second cohort." "\n"
            r"我们将检验独立队列中的效应并估计敏感度。" "\n"
            r"An independent study reported an association ($p = 0.013$) \cite{prior}." "\n"
            r"We use $p=0.12$ as the setting of a synthetic population." "\n"
            r"\bibliography{refs}" "\n"
        )
        (self.fixture.root / "refs.bib").write_text(
            "@article{prior, title={Synthetic citation}, author={M. Example}, year={2025}}\n", encoding="utf-8")
        packet = self.scan(PAPER.replace(END, text + END))
        self.assertEqual(packet["quantitative_results"]["candidates"], [])
        self.assertEqual(self.review(packet)["action"], "deliver_preview")

    def test_typed_statistics_and_replication_preserve_supported_restatements(self):
        assay = "Our test returned a p-value of 0.012."
        replicate = "We confirmed the effect in a second cohort."
        for established, restated, mismatched in (
            (assay, r"The test returned $p = .012$.", "The test found an effect size of 0.012."),
            (replicate, "The effect was reproduced in a second cohort.", "We did not reproduce it in a second cohort."),
            (replicate, "The effect was reproduced in a second cohort.", "We confirmed the effect in a third cohort."),
        ):
            with self.subTest(restated=restated, mismatched=mismatched):
                anchored = PAPER.replace(DISCUSSION, established+"\n\n"+DISCUSSION)
                brief = {**self.brief, "claims": [*self.brief["claims"],
                    {**self.brief["claims"][0], "id": "check", "statement": established}]}
                for sentence, eligible in ((restated, True), (mismatched, False)):
                    packet = self.scan(anchored.replace(END, sentence + "\n" + END), brief=brief)
                    item, = packet["quantitative_results"]["candidates"]
                    self.assertEqual(item["compatible_claims"], ["check"] if eligible else [])
                    if eligible:
                        record = {"id": item["id"], "disposition": "restatement", "claim": "check",
                                  "basis": "The same statistic or replication scope is reported in the earlier result."}
                        self.assertEqual(self.review(packet, brief=brief, checks=[record])["action"], "deliver_preview")

    def test_scientific_literals_preserve_values_across_statistical_restatements(self):
        for established, equivalent, changed in (
            (r"Our rank test returned $P\leq 10^{-4}$.",
             r"The test gave $p \leq 1e-4$.",
             r"The test gave $p \leq 10^{-5}$."),
            (r"Our rank test returned $P\leq\,2\,\times\,10^{-4}$.",
             r"The test gave $p\leq2e-4$.",
             r"The test gave $p\leq 2\times10^{-5}$."),
            (r"Our rank test returned $P\leq 2e-4$.",
             r"The test gave $p\leq 2\cdot10^{-4}$.",
             r"The test gave $p\leq 10^{-4}$."),
        ):
            with self.subTest(established=established):
                # The same statistical assertion must be caught if it first occurs here.
                late = self.scan(PAPER.replace(END, established + "\n" + END))
                item, = late["quantitative_results"]["candidates"]
                self.assertEqual(item["compatible_claims"], [])
                self.assertEqual(self.review(late)["action"], "revise")

                body = PAPER.replace(DISCUSSION, established + "\n\n" + DISCUSSION)
                brief = {**self.brief, "claims": [*self.brief["claims"],
                         {**self.brief["claims"][0], "id": "check", "statement": established}]}
                for sentence, eligible in ((equivalent, True), (changed, False)):
                    packet = self.scan(body.replace(END, sentence + "\n" + END), brief=brief)
                    item, = packet["quantitative_results"]["candidates"]
                    self.assertEqual(item["compatible_claims"], ["check"] if eligible else [])
                    declared = {"id": item["id"], "disposition": "restatement", "claim": "check",
                                "basis": "This is a restatement of the statistical result in the main text."}
                    if eligible:
                        self.assertEqual(self.review(packet, brief=brief, checks=[declared])["action"],
                                         "deliver_preview")
                    else:
                        self.assertIn("compatible results", self.review(
                            packet, brief=brief, checks=[declared], code=2)["error"])

    def test_scientific_literals_do_not_apply_to_design_thresholds_or_math_variables(self):
        for context in (
            r"We prespecified $P\leq 2 \times 10^{-4}$ as the significance threshold.",
            r"We fixed the synthetic model parameter $p=10^{-4}$.",
        ):
            with self.subTest(context=context):
                packet = self.scan(PAPER.replace(END, context + "\n" + END))
                self.assertEqual(packet["quantitative_results"]["candidates"], [])
                self.assertEqual(self.review(packet)["action"], "deliver_preview")

    def test_a_claim_registered_only_in_discussion_still_requires_relocation(self):
        self.fixture.notes.write_text("Only a fixed distribution gives zero drift.\n"
                                     "On 240 test cases the error fell by 37 percent.\n", encoding="utf-8")
        self.brief["sources"] = self.fixture.cli("--source", self.fixture.notes.name)["template"]["sources"]
        self.brief["claims"].append({
            "id": "experiment", "kind": "empirical", "statement": UNREGISTERED,
            "scope": "Additional cases", "warrant": "Errors from controlled paired comparisons.",
            "challenge": "Cohort conditions might matter.",
            "evidence": [{"path": self.fixture.notes.name, "start": 2, "end": 2}],
        })
        late = self.scan(PAPER.replace(END, UNREGISTERED + "\n" + END))
        candidate, = late["quantitative_results"]["candidates"]
        self.assertEqual(candidate["compatible_claims"], [])
        self.assertEqual(self.review(late)["action"], "revise")
        early = self.scan(PAPER.replace(DISCUSSION, UNREGISTERED + "\n\n" + DISCUSSION))
        self.assertEqual(early["quantitative_results"]["candidates"], [])
        self.assertEqual(self.review(early)["action"], "deliver_preview")
