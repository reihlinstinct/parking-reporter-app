"""Require an independently reviewed source, unchanged across the reader's whole import closure."""
import ast
import os
import re
from pathlib import Path
from case_readonly import assert_read_day
from submission_branch import github_read

# The workflow that wires the reader together is protected by path; everything
# else is derived from what the reader imports, so a module added to the reader
# later is protected without anyone remembering to list it.
WORKFLOW = '.github/workflows/case-readonly.yml'
ENTRY = ('scripts/case_readonly_source_guard.py',)
# The compare endpoint lists at most 250 commits and 300 changed files. Reaching
# either limit means the answer may be truncated, so both are refused at the cap
# rather than above it.
MAX_COMMITS = 250
MAX_FILES = 300


def _repository_root():
    return Path(__file__).resolve().parent.parent


def _module_index(root):
    paths = set()
    by_stem = {}
    for path in sorted(root.rglob('*.py')):
        if path.name == '__init__.py':
            continue
        relative = path.relative_to(root).as_posix()
        if any(part.startswith('.') for part in relative.split('/')):
            continue
        paths.add(relative)
        by_stem.setdefault(path.stem, []).append(relative)
    return paths, by_stem


def _imported_modules(path):
    """Dotted module names imported anywhere in the file, including inside functions."""
    tree = ast.parse(path.read_text(encoding='utf-8'))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module)
    return names


def _resolve(name, paths, by_stem):
    """Repository files a dotted import can load, or nothing for stdlib and packages."""
    relative = name.replace('.', '/')
    found = {candidate for candidate in (
        relative + '.py', relative + '/__init__.py',
        'scripts/' + relative + '.py', 'scripts/' + relative + '/__init__.py') if candidate in paths}
    if not found:
        found.update(by_stem.get(name.split('.')[0], ()))
    return found


def protected_paths(root=None):
    """Every repository file the reader executes, computed from its imports.

    Standard-library and third-party imports resolve to no repository file and
    are skipped. A local name that resolves to more than one file protects all
    of them, so an ambiguous import widens the guard instead of narrowing it. A
    file that cannot be parsed refuses the whole check.
    """
    root = Path(root or _repository_root())
    paths, by_stem = _module_index(root)
    closure = set()
    queue = list(ENTRY)
    while queue:
        relative = queue.pop()
        if relative in closure:
            continue
        closure.add(relative)
        try:
            names = _imported_modules(root / relative)
        except (OSError, SyntaxError) as error:
            raise ValueError('reader import closure refused') from error
        for name in sorted(names):
            for candidate in sorted(_resolve(name, paths, by_stem)):
                if candidate not in closure:
                    queue.append(candidate)
    closure.add(WORKFLOW)
    return frozenset(closure)


def _reviewed(sha, env, read):
    result = read('/commits/' + sha + '/status?per_page=100', env)
    statuses = result.get('statuses', [])
    if result.get('total_count') != len(statuses) or len(statuses) > 100:
        raise ValueError('review inventory refused')
    gates = [s for s in statuses if s.get('context') == 'Independent review gate']
    if len(gates) != 1 or gates[0].get('state') != 'success':
        raise ValueError('exact source independent review required')


def _unchanged_protected_paths(sha, head, env, read, protected):
    if sha == head:
        return
    result = read('/compare/' + sha + '...' + head, env)
    if result.get('status') not in ('ahead', 'identical'):
        raise ValueError('reviewed source is not an ancestor of the executing commit')
    if result.get('total_commits', 0) >= MAX_COMMITS or result.get('ahead_by', 0) >= MAX_COMMITS:
        raise ValueError('compare inventory refused')
    files = result.get('files')
    if not isinstance(files, list) or len(files) >= MAX_FILES:
        raise ValueError('compare file inventory refused')
    if result.get('total_commits') and not files:
        raise ValueError('compare file inventory refused')
    for entry in files:
        if entry.get('filename') in protected or entry.get('previous_filename') in protected:
            raise ValueError('protected source changed after review')


def verify(env, read=github_read, now=None):
    assert_read_day(now, env)
    sha = env.get('READ_SOURCE_SHA', '')
    head = env.get('GITHUB_SHA', '')
    if not re.fullmatch('[0-9a-f]{40}', sha) or not re.fullmatch('[0-9a-f]{40}', head):
        raise ValueError('source SHA refused')
    protected = protected_paths()
    _reviewed(sha, env, read)
    _unchanged_protected_paths(sha, head, env, read, protected)


if __name__ == '__main__':
    try:
        verify(os.environ)
    except Exception:
        raise SystemExit('READ_ONLY_SOURCE_REFUSED') from None
    print('READ_ONLY_EXACT_SOURCE_VERIFIED')
