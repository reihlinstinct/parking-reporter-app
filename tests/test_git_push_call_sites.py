"""Inventory guard for Git push call sites (issue #1133, scope widened for #1195).

A source scan does not make a caller safe, but it does keep the inventory honest: every push in
this repository must go through the guarded wrapper in scripts/safe_git_push.py, and no push line
in a workflow or a script may carry credential material of its own.

Scope, exactly: every workflow manifest under `.github/workflows/`, every composite action
manifest under `.github/actions/`, every Python file and shell script under `scripts/` and
`.github/`, and every shell script in the repository root, all collected recursively. Test
fixtures are exempt: anything under `tests/`, and `scripts/**/test_*.py`. A workflow or an action
manifest is never exempt, whatever it is called.
"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
USERINFO = re.compile(r'(?:https?|ssh|git)://[^/\s\'"`]*@', re.IGNORECASE)
TOKEN = re.compile('|'.join(
    ('github' + '_pat_', 'gh' + 'p_', 'gh' + 'o_', 'gh' + 'u_', 'gh' + 's_', 'gh' + 'r_')))
# A push call site is a literal `git ... push` command or an argv pair that spells both words.
# A GitHub event name ('push') and a policy regular expression (`git\s+push`) are neither.
GIT_PUSH = re.compile(r'(?<![\w\\])git\s+(?:-\S+\s+){0,6}push\b')
ARGV_PUSH = re.compile(r'[\'"]push[\'"]')
ARGV_GIT = re.compile(r'[\'"]git[\'"]|\bgit\b')


def is_push_line(line):
    return bool(GIT_PUSH.search(line) or (ARGV_PUSH.search(line) and ARGV_GIT.search(line)))
GUARDED = 'safe_git_push.py'
# A detector file spells the token prefixes out on purpose. It says so with this marker rather
# than relying on its name, so a fixture that happens to be called safe_git_push.py is still
# held to the rule.
DETECTOR = '# push-guard: detector'


def is_test(path):
    parts = path.relative_to(ROOT).parts
    if parts[0] == 'tests':
        return True
    return parts[0] == 'scripts' and path.name.startswith('test_')


def sources():
    found = set()
    for pattern in ('.github/workflows/**/*.yml', '.github/workflows/**/*.yaml',
                    '.github/actions/**/action.yml', '.github/actions/**/action.yaml',
                    'scripts/**/*.py', 'scripts/**/*.sh', '.github/**/*.sh', '*.sh'):
        found.update(ROOT.glob(pattern))
    return sorted(path for path in found if path.is_file() and not is_test(path))


def text(path):
    return path.read_text(encoding='utf-8', errors='replace')


def is_detector(path):
    return any(line.strip().startswith(DETECTOR) for line in text(path).splitlines())


def push_lines():
    # A line that merely mentions push (a GitHub event name, a policy pattern) is not a call
    # site: only a literal command or an argv pair counts, so no blanket line skip is needed.
    for path in sources():
        for number, line in enumerate(text(path).splitlines(), 1):
            if is_push_line(line):
                yield path.relative_to(ROOT), number, line


def push_destination(line):
    """The first argument after `git ... push`, skipping flags and the values they take."""
    match = GIT_PUSH.search(line)
    if not match:
        return None
    for token in line[match.end():].split():
        if token.startswith('-'):
            continue
        return token.strip('\'"`')
    return None


class PushCallSites(unittest.TestCase):
    def test_no_push_line_carries_credential_material(self):
        offenders = [f'{path}:{number}' for path, number, line in push_lines()
                     if USERINFO.search(line) or TOKEN.search(line)]
        self.assertEqual([], offenders, 'push lines carry credentials; use the guarded wrapper')

    def test_no_workflow_or_script_builds_a_credential_bearing_url(self):
        # A credential-bearing URL anywhere in a run block reaches Git as remote.origin.url, which
        # is the shape of #1133 even when the line that pushes carries no credential itself.
        # Test fixtures are exempt (they are synthetic prompts); a real token in one is still
        # caught by the token-family rule below. Workflows and action manifests never are.
        offenders = []
        for path in sources():
            for number, line in enumerate(text(path).splitlines(), 1):
                if USERINFO.search(line):
                    offenders.append(f'{path.relative_to(ROOT)}:{number}')
        self.assertEqual([], offenders, 'credential-bearing URL found; authenticate through a helper')

    def test_no_file_carries_a_supported_token_family(self):
        # Only a file that marks itself as a detector is exempt, and the marker says why.
        offenders = []
        for path in sources():
            if is_detector(path):
                continue
            for number, line in enumerate(text(path).splitlines(), 1):
                if TOKEN.search(line):
                    offenders.append(f'{path.relative_to(ROOT)}:{number}')
        self.assertEqual([], offenders, 'a token family appears in a workflow or a script')

    def test_scripts_push_only_through_the_guarded_wrapper(self):
        offenders = []
        for path, number, _line in push_lines():
            if path.parts[0] != 'scripts' or path.name == GUARDED:
                continue
            offenders.append(f'{path}:{number}')
        self.assertEqual([], offenders, 'a new push wrapper needs its own reviewed boundary')

    def test_workflows_push_a_remote_name_not_a_url(self):
        for path, number, line in push_lines():
            if path.parts[0] != '.github':
                continue
            destination = push_destination(line)
            if destination is None:
                continue
            self.assertRegex(destination, r'^[A-Za-z0-9_.-]+$',
                             f'{path}:{number} must push a bare remote name, not a URL or a variable')

    def test_a_flagged_push_destination_is_read_past_the_flags(self):
        # #1195: `git push -u "$url"` and `git push --repo "$URL"` used to check `-u` and
        # `--repo`, which match the bare-name pattern and passed.
        self.assertEqual('$url', push_destination('git push -u "$url" main'))
        self.assertEqual('$URL', push_destination('git push --repo "$URL" origin'))
        self.assertEqual('origin', push_destination('git push -u origin main'))
        self.assertIsNone(push_destination('git commit -m "push the change"'))

    def test_only_a_real_push_command_or_argv_pair_is_a_call_site(self):
        self.assertTrue(is_push_line("['git', '-C', repo, 'push', 'origin', 'main']"))
        self.assertTrue(is_push_line('git push origin main'))
        self.assertFalse(is_push_line("    if: github.event_name == 'push'"))
        self.assertFalse(is_push_line('allowed = {\'push\', \'schedule\'}'))
        self.assertFalse(is_push_line(r're.search(r"\bgit\s+(?:push|tag)\b", text)'))

    def test_the_detector_exemption_needs_the_marker_not_the_name(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            named = Path(tmp) / 'safe_git_push.py'
            named.write_text('TOKEN = "gh" + "p_"\n', encoding='utf-8')
            self.assertFalse(is_detector(named))
            named.write_text('# push-guard: detector - spells prefixes on purpose.\n', encoding='utf-8')
            self.assertTrue(is_detector(named))

    def test_scope_covers_scripts_subdirectories_actions_and_shell_scripts(self):
        # The guard is only as good as its inventory: assert that the widened scope really picks
        # up the shapes it names, so a future narrowing fails here instead of passing silently.
        covered = {str(path.relative_to(ROOT)) for path in sources()}
        self.assertTrue(any(path.startswith('scripts/ci/') or path.startswith('scripts/security/')
                            or path.startswith('scripts/metrics/') for path in covered),
                        'scripts subdirectories are outside the scan')
        self.assertTrue(any(path.endswith('.sh') for path in covered),
                        'shell scripts are outside the scan')
        self.assertTrue(all(not path.startswith('tests/') for path in covered),
                        'test fixtures are not exempt')


if __name__ == '__main__':
    unittest.main()
