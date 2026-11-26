"""Check the executable workflow copy without importing or running either gate."""
import ast
from pathlib import Path
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[1]


def embedded_gate(workflow):
    marker = "python3 - <<'PYCODE'"
    lines = workflow.splitlines()
    starts = [i for i, line in enumerate(lines) if line.strip() == marker]
    if len(starts) != 1:
        raise ValueError('expected one embedded review gate')
    start = starts[0]
    indent = lines[start][:len(lines[start]) - len(lines[start].lstrip())]
    end = next((i for i in range(start + 1, len(lines))
                if lines[i] == indent + 'PYCODE'), None)
    if end is None:
        raise ValueError('unterminated embedded review gate')
    return textwrap.dedent('\n'.join(lines[start + 1:end])) + '\n'


def same_program(source, workflow):
    # AST equality ignores harmless whitespace/comments, not literals or control flow.
    return ast.dump(ast.parse(source), include_attributes=False) == ast.dump(
        ast.parse(embedded_gate(workflow)), include_attributes=False)


class ReviewGateWorkflowParityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / 'scripts/ci/review_gate.py').read_text()
        cls.workflow = (ROOT / '.github/workflows/review-gate.yml').read_text()

    def test_checked_in_executable_copies_match(self):
        self.assertTrue(same_program(self.source, self.workflow))

    def test_saved_child_pin_drift_is_detected(self):
        tree = ast.parse(self.source)
        pins = next(n for n in tree.body if isinstance(n, ast.Assign)
                    and any(isinstance(t, ast.Name) and t.id == 'SAVED_CHILDREN'
                            for t in n.targets))
        literal = next(n.value for n in ast.walk(pins.value)
                       if isinstance(n, ast.Constant) and isinstance(n.value, str)
                       and len(n.value) == 40)
        self.assertFalse(same_program(self.source.replace(literal, '0' * 40), self.workflow))
        self.assertFalse(same_program(self.source, self.workflow.replace(literal, '0' * 40)))

    def test_logic_drift_is_detected(self):
        changed = self.source + '\nPARITY_SENTINEL = True\n'
        self.assertFalse(same_program(changed, self.workflow))

    def test_missing_duplicate_and_unterminated_blocks_refuse(self):
        for text in ['', self.workflow + self.workflow,
                     self.workflow.rsplit('          PYCODE', 1)[0]]:
            with self.subTest(text_length=len(text)), self.assertRaises(ValueError):
                same_program(self.source, text)

    def test_nonfunctional_comment_is_allowed(self):
        self.assertTrue(same_program('# added explanation\n' + self.source, self.workflow))


if __name__ == '__main__':
    unittest.main()
