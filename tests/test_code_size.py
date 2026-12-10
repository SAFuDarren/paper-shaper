"""Size ratchet for maintainability (#82).

Modules split from the controller stay small. Elsewhere, existing long functions may only shrink, and no new
function may exceed the limit; the issues that next change those files decompose them.
"""
import ast
from pathlib import Path
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
CONTROLLER = {"framework.py", "cli_spec.py"} | {p.name for p in SCRIPTS.glob("workflow_*.py")} - {"workflow_state.py"}
MAX_MODULE_LINES = 1200
MAX_FUNCTION_LINES = 150
EXEMPT = {("cli_spec.py", "parser")}
# Existing long functions outside the controller: (file, function) -> current length. Lower these as they shrink.
RATCHET = {
    ("ladder_scan.py", "scan"): 782,
    ("wording_lint.py", "lint"): 378,
    ("review_render.py", "render"): 188,
    ("research_map.py", "validate"): 170,
}


def functions(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield node.name, node.end_lineno - node.lineno + 1


class CodeSizeTest(unittest.TestCase):
    def test_modules_stay_within_line_budget(self):
        for path in SCRIPTS.glob("*.py"):
            lines = len(path.read_text(encoding="utf-8").splitlines())
            self.assertLessEqual(lines, MAX_MODULE_LINES, f"{path.name} has {lines} lines")

    def test_functions_stay_within_budget_or_only_shrink(self):
        for path in SCRIPTS.glob("*.py"):
            for name, length in functions(path):
                key = (path.name, name)
                if length <= MAX_FUNCTION_LINES or key in EXEMPT:
                    continue
                self.assertNotIn(path.name, CONTROLLER, f"{path.name}:{name} has {length} lines")
                self.assertIn(key, RATCHET, f"new long function {path.name}:{name} ({length} lines)")
                self.assertLessEqual(length, RATCHET[key], f"{path.name}:{name} grew to {length} lines")


if __name__ == "__main__":
    unittest.main()
