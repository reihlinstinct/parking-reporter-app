"""Inventory guard for Git push call sites (issue #1133).

A source scan does not make a caller safe, but it does keep the inventory honest: every push in
this repository must go through the guarded wrapper in scripts/safe_git_push.py, and no push line
in a workflow or a script may carry credential material of its own.
"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
USERINFO = re.compile(r'https?://[^/\s\'"`]*@', re.IGNORECASE)
TOKEN = re.compile('|'.join(
    ('github' + '_pat_', 'gh' + 'p_', 'gh' + 'o_', 'gh' + 'u_', 'gh' + 's_', 'gh' + 'r_')))
PUSH = re.compile(r'\bgit\b[^\n]*\bpush\b|\[[\'"]push[\'"]\]|[\'"]push[\'"]')
GUARDED = 'safe_git_push.py'


def sources():
    return (sorted((ROOT / '.github' / 'workflows').glob('*.yml')) +
            sorted((ROOT / 'scripts').glob('*.py')))


def push_lines():
    for path in sources():
        for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
            # A regular expression that mentions push (a policy check, for example) is not a
            # call site; only a line that spells a command or an argv element counts.
            if 're.compile(' in line or 're.search(' in line or '\\s+' in line or '(?:' in line:
                continue
            if PUSH.search(line):
                yield path.relative_to(ROOT), number, line


class PushCallSites(unittest.TestCase):
    def test_no_push_line_carries_credential_material(self):
        offenders = [f'{path}:{number}' for path, number, line in push_lines()
                     if USERINFO.search(line) or TOKEN.search(line)]
        self.assertEqual([], offenders, 'push lines carry credentials; use the guarded wrapper')

    def test_scripts_push_only_through_the_guarded_wrapper(self):
        offenders = []
        for path, number, _line in push_lines():
            if path.parts[0] != 'scripts' or path.name.startswith('test_'):
                continue
            if path.name != GUARDED:
                offenders.append(f'{path}:{number}')
        self.assertEqual([], offenders, 'a new push wrapper needs its own reviewed boundary')

    def test_workflows_push_a_remote_name_not_a_url(self):
        for path, number, line in push_lines():
            if path.parts[0] != '.github':
                continue
            match = re.search(r'\bpush\s+(\S+)', line)
            if not match:
                continue
            destination = match.group(1).strip('\'"')
            self.assertNotIn('://', destination,
                             f'{path}:{number} pushes to a URL instead of a remote name')


if __name__ == '__main__':
    unittest.main()
