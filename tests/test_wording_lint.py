"""Verify terminology, claim wording, boilerplate, sentence, style, and table lint (#59)."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
CLI = SCRIPTS / "framework.py"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(ROOT / "tests"))

import wording_lint as wl


def write_files(root, mapping):
    for rel, content in mapping.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


class WordingLintTest(unittest.TestCase):
    def run_cli(self, *args, env_extra=None, code=0):
        env = dict(os.environ)
        if env_extra:
            env.update(env_extra)
        proc = subprocess.run(
            [sys.executable, "-B", str(CLI), *args],
            cwd=ROOT, capture_output=True, encoding="utf-8", env=env, timeout=30,
        )
        self.assertEqual(proc.returncode, code, proc.stderr or proc.stdout)
        return proc.stdout

    def test_en_multifile_fixture_hits_every_rule_and_withholds_internal_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            long_sent = " ".join(f"word{i}" for i in range(44)) + "."
            write_files(root, {
                "main.tex": (
                    "\\documentclass{article}\n"
                    "\\begin{document}\n"
                    "\\input{sections/intro}\n"
                    "\\input{sections/method}\n"
                    "\\end{document}\n"
                ),
                "sections/intro.tex": (
                    "\\section{Introduction}\\label{sec:intro}\n"
                    "We use secret_proj_99 and QZXY here, along with shadow-cache before it is defined. "
                    "It is worth noting that our novel framework always achieves state-of-the-art accuracy "
                    "and significantly beats baselines without a test.\n\n"
                    "This shows that the result may possibly seem to improve latency. "
                    "\\cite{a2024} shows another angle \\cite{a,b,c,d,e}.\n\n"
                    "Our bounded cache stabilizes distributed queues under heavy skew. "
                    "Completely fresh telemetry dashboards across remote data centers monitor this bounded cache.\n\n"
                    "We optimize color behavior in Fig.~\\ref{fig:1} and section~\\ref{sec:method}.\n"
                ),
                "sections/method.tex": (
                    "\\section{Method}\\label{sec:method}\n"
                    "We prove empirically that the capped buffer works better. "
                    "We also optimise colour in Figure~\\cref{fig:2} and Section~\\ref{sec:intro}.\n\n"
                    + long_sent + "\n\n"
                    "\\begin{table}[t]\n"
                    "\\caption{Comparison of baseline and method.}\n"
                    "\\begin{tabular}{|l|c|}\n"
                    "Method & Score \\\\\n"
                    "Base & 12.3 \\\\\n"
                    "Ours & \\textbf{14.56} \\\\\n"
                    "\\end{tabular}\\end{table}\n"
                ),
                "terms.json": json.dumps({
                    "internal": ["secret_proj_99"],
                    "terms": [{
                        "term": "shadow-cache",
                        "plain_definition": "a fixed-size index mirror",
                        "first_defined_in": "Method",
                        "avoid_synonyms": ["capped buffer"],
                    }],
                }),
            })

            raw_out = self.run_cli(
                "audit", str(root), "--existing", "--entry", "main.tex",
                "--wording", "--terms", str(root / "terms.json"),
            )
            payload = json.loads(raw_out)
            findings = payload["wording"]["findings"]
            found_ids = {f["check_id"] for f in findings}
            expected_ids = {
                "check:lint.internal_ids",
                "check:lint.explain_first",
                "check:lint.definition_before_use",
                "check:lint.concept_drift",
                "check:lint.claim_wording",
                "check:lint.stacked_hedges",
                "check:lint.boilerplate",
                "check:lint.unanchored_this",
                "check:lint.sentence_length",
                "check:lint.old_before_new",
                "check:lint.citation_subject",
                "check:lint.citation_bundle",
                "check:lint.style_consistency",
                "check:display.table_style",
            }
            missing = sorted(expected_ids - found_ids)
            self.assertEqual(missing, [], f"missed lint rules: {missing}")

            # Verify internal token is withheld in both token and message
            internal_hits = [f for f in findings if f["check_id"] == "check:lint.internal_ids"]
            self.assertEqual(len(internal_hits), 1)
            self.assertEqual(internal_hits[0]["token"], "[withheld]")
            self.assertNotIn("secret_proj_99", json.dumps(internal_hits))

            # Verify all three table style defects caught
            table_msgs = " ".join(f["message"] for f in findings if f["check_id"] == "check:display.table_style")
            self.assertIn("vertical rules", table_msgs)
            self.assertIn("decimal", table_msgs)
            self.assertIn("bold", table_msgs)

    def test_chinese_fixture_and_cp1252_stability(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            long_zh = "本方法在固定内存预算下通过分层有界索引结构稳定控制分布式检索任务的尾部延迟并在多种查询偏斜分布下保持可预测的吞吐表现与内存上界从而避免缓存抖动导致的极端长尾现象发生。"
            write_files(root, {
                "main.tex": (
                    "\\documentclass{article}\n"
                    "\\begin{document}\n"
                    "\\section{引言}\n"
                    "值得注意的是，本文首次提出并证明该方法显著优于基线，可能或许在一定程度上有效。\n\n"
                    + long_zh + "\n"
                    "\\end{document}\n"
                ),
            })
            out = self.run_cli(
                "audit", str(root), "--existing", "--entry", "main.tex", "--wording",
                env_extra={"PYTHONIOENCODING": "cp1252"},
            )
            payload = json.loads(out)
            found = {f["check_id"] for f in payload["wording"]["findings"]}
            for cid in (
                "check:lint.boilerplate",
                "check:lint.claim_wording",
                "check:lint.stacked_hedges",
                "check:lint.sentence_length",
            ):
                self.assertIn(cid, found, f"missing ZH rule {cid}")

    def test_clean_controls_have_zero_false_alarms(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            en = root / "en"
            zh = root / "zh"
            write_files(en, {
                "main.tex": (
                    "\\documentclass{article}\n"
                    "\\begin{document}\n"
                    "\\section{Introduction}\\label{sec:intro}\n"
                    "Distributed lookups stall when hot keys miss local memory. "
                    "We introduce a bounded index cache (BIC) to control lookup latency under fixed memory. "
                    "Our measurements indicate a substantial latency drop ($p < 0.01$, paired t-test) in Fig.~\\ref{fig:1}.\n\n"
                    "\\begin{theorem}Under bounded arrival rate, tail latency remains finite.\\end{theorem}\n"
                    "\\begin{proof}We prove the bound by induction on queue depth.\\end{proof}\n\n"
                    "\\begin{table}[t]\n"
                    "\\caption{Bounded caching lowers latency; bold indicates best score per metric.}\n"
                    "\\begin{tabular}{lc}\n"
                    "\\toprule\n"
                    "Method & Latency \\\\\n"
                    "\\midrule\n"
                    "Base & 14.2 \\\\\n"
                    "Ours & \\textbf{10.1} \\\\\n"
                    "\\bottomrule\n"
                    "\\end{tabular}\\end{table}\n"
                    "\\end{document}\n"
                ),
            })
            write_files(zh, {
                "main.tex": (
                    "\\documentclass{article}\n"
                    "\\begin{document}\n"
                    "\\section{引言}\n"
                    "热点查询未命中会放大尾部延迟。本文提出有界缓存策略，在固定内存下控制检索开销。"
                    "配对 t 检验表明尾部延迟显著下降（p < 0.01）。\n"
                    "\\end{document}\n"
                ),
            })
            self.assertEqual(wl.lint(en, ["main.tex"])["findings"], [])
            self.assertEqual(wl.lint(zh, ["main.tex"])["findings"], [])

    def test_author_preference_enforced_and_workflow_internal_ids_auto_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_files(root, {
                "unit2.tex": (
                    "\\documentclass{article}\n"
                    "\\begin{document}\n"
                    "\\section{Evaluation}\n"
                    "We leverage our magical framework from R04 and C1 to evaluate the cache.\n"
                    "\\end{document}\n"
                ),
            })
            prefs = {
                "version": "1",
                "rules": [{
                    "id": "pref_ban",
                    "category": "banned_phrase",
                    "rule": "Avoid 'leverage our magical'",
                    "pattern": "leverage our magical",
                    "message_ref": "author-msg-7",
                    "confirmed": True,
                }],
            }
            rep = wl.lint(root, ["unit2.tex"], author_preferences=prefs, workflow_ids=["C1", "R04"])
            ids = {f["check_id"] for f in rep["findings"]}
            self.assertIn("check:lint.boilerplate", ids)
            self.assertIn("check:lint.internal_ids", ids)
            # Confirm internal IDs withheld
            for f in rep["findings"]:
                if f["check_id"] == "check:lint.internal_ids":
                    self.assertEqual(f["token"], "[withheld]")
                    self.assertNotIn("R04", f["message"])
                    self.assertNotIn("C1", f["message"])


if __name__ == "__main__":
    unittest.main()
