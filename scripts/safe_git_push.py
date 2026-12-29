"""Publish one commit to origin without exposing credentials or Git output."""
# push-guard: detector - this module spells the token prefixes out on purpose.
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


class PushRefused(RuntimeError):
    """A value-free diagnostic safe to show to the operator."""


URL = re.compile(r'https://github\.com/reihlinstinct/[A-Za-z0-9][A-Za-z0-9._-]{0,99}\Z')
REF = re.compile(r'refs/heads/[A-Za-z0-9][A-Za-z0-9._/-]{0,180}\Z')
SHA = re.compile(rb'[0-9a-f]{40}\n\Z')
TOKEN_PREFIXES = ('github' + '_pat_', 'gh' + 'p_', 'gh' + 'o_', 'gh' + 'u_', 'gh' + 's_', 'gh' + 'r_')
# Keys that carry credential material or run a command of their own are refused by name: a push
# must reach GitHub through this module's askpass pipe and nothing else. Ordinary keys such as
# remote.origin.fetch or a credential-free remote.origin.url stay allowed; the effective URL is
# compared to the expected origin further down.
CREDENTIAL_SECTIONS = tuple(x.encode() for x in (
    'core.sshcommand', 'credential.', 'include.', 'includeif.', 'lfs.', 'url.'))
# A .url value is not refused by name: a credential-free one is legitimate, and the effective
# origin is compared to the expected URL below, so a credential-bearing one is already refused
# by the value rules above.
CREDENTIAL_SUFFIXES = tuple(x.encode() for x in ('.access', '.extraheader', '.proxy', '.pushurl'))
# A URL with userinfo anywhere in the config is refused even under a key this module has not
# enumerated, and so is a value that looks like a supported token family.
USERINFO = re.compile(rb'(?:https?|ssh|git)://[^/\s]*@', re.IGNORECASE)
TOKEN_VALUE = re.compile(rb'(?:' + b'|'.join(prefix.encode('ascii') for prefix in TOKEN_PREFIXES) + rb')')
ASKPASS = '''#!/usr/bin/env python3
import os
from pathlib import Path
import re
import sys
prompt = sys.argv[1] if len(sys.argv) == 2 else ''
match = re.fullmatch(r"(Username|Password) for 'https://([^']+)':\\s*", prompt)
if match:
    kind, authority = match.groups()
    if kind == 'Username' and authority == 'github.com':
        print('x-access-token')
        raise SystemExit(0)
    if kind == 'Password' and authority == 'x-access-token@github.com':
        try:
            sys.stdout.write(Path(os.environ['PUBLISH_CREDENTIAL_FILE']).read_text().strip() + '\\n')
            raise SystemExit(0)
        except (OSError, UnicodeError):
            pass
raise SystemExit(1)
'''


def _git(args, cwd, env, *, capture=False, run=subprocess.run):
    """Git streams never go to the caller, even on a successful operation."""
    try:
        result = run(['git', *args], cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                     stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, check=False, timeout=120)
        if result.returncode != 0:
            raise PushRefused('Git operation failed; no Git output was emitted')
        if capture:
            data = result.stdout
            if not isinstance(data, bytes) or len(data) > 262_144:
                raise PushRefused('Git metadata could not be checked safely')
            return data
    except (OSError, subprocess.SubprocessError, ValueError):
        raise PushRefused('Git operation failed; no Git output was emitted') from None


def publish_head(repo, expected_url, branch_ref, credential_file, *, run=subprocess.run):
    """Non-forced push of HEAD only. No local remote or branch configuration writes."""
    if (not isinstance(expected_url, str) or not URL.fullmatch(expected_url) or
            any(prefix in expected_url for prefix in TOKEN_PREFIXES)):
        raise PushRefused('Expected a credential-free GitHub HTTPS remote')
    if (not isinstance(branch_ref, str) or not REF.fullmatch(branch_ref) or
            any(prefix in branch_ref for prefix in TOKEN_PREFIXES)):
        raise PushRefused('A fully qualified destination branch is required')
    env = {k: os.environ[k] for k in ('PATH', 'HOME', 'LANG', 'LC_ALL') if k in os.environ}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull,
               GIT_CONFIG_NOSYSTEM='1', GIT_TERMINAL_PROMPT='0', GIT_ALLOW_PROTOCOL='https')
    repo = Path(repo).resolve()
    git = lambda args, *, capture=False: _git(args, repo, env, capture=capture, run=run)
    git(['check-ref-format', branch_ref])
    # Inspect raw local/worktree config before asking Git to resolve URLs: we do not
    # want conditional includes, rewrite rules or credential-bearing URLs in a
    # publishable checkout. Never return the offending key or value.
    local = git(['config', '--local', '--no-includes', '--null', '--list'], capture=True)
    configs = [local]
    if any(row.partition(b'\n')[0].lower() == b'extensions.worktreeconfig'
           for row in local.split(b'\0')):
        # Git rejects --worktree on linked worktrees when this extension is off.
        # When present, read Git's normalized boolean before inspecting the file.
        enabled = git(['config', '--local', '--no-includes', '--type=bool',
                       '--get', 'extensions.worktreeConfig'], capture=True)
        if enabled == b'true\n':
            configs.append(git(['config', '--worktree', '--no-includes', '--null', '--list'], capture=True))
        elif enabled != b'false\n':
            raise PushRefused('Could not check the Git worktree configuration')
    for settings in configs:
        for row in settings.split(b'\0'):
            key, _, value = row.partition(b'\n')
            key = key.lower()
            if key == b'core.hookspath':
                raise PushRefused('Configured client hooks require a separate publishing route')
            # Includes and rewrite rules change which host a URL resolves to, so they are
            # refused outright rather than inspected.
            if key.startswith((b'include.', b'includeif.', b'url.')):
                raise PushRefused('Unsafe Git remote configuration; no push attempted')
            # Credential material in any value, under any key, is refused before Git sees it:
            # a URL userinfo or a supported token family is enough on its own.
            if USERINFO.search(value) or TOKEN_VALUE.search(value):
                raise PushRefused('Unsafe Git remote configuration; no push attempted')
            if key.startswith(CREDENTIAL_SECTIONS) or (
                    key.endswith(CREDENTIAL_SUFFIXES) and
                    key.startswith((b'http.', b'remote.', b'submodule.'))):
                raise PushRefused('Configured credential material requires a separate publishing route')
    origin = expected_url.encode('ascii') + b'\n'
    for options in (['--all'], ['--all', '--push']):
        if git(['remote', 'get-url', *options, 'origin'], capture=True) != origin:
            raise PushRefused('Effective origin does not match the expected remote')
    hook = git(['rev-parse', '--path-format=absolute', '--git-path', 'hooks/pre-push'], capture=True)
    if not hook.endswith(b'\n') or b'\n' in hook[:-1]:
        raise PushRefused('Could not check for a required client hook')
    hook_path = Path(os.fsdecode(hook[:-1]))
    if not hook_path.is_absolute() or hook_path.is_file() and os.access(hook_path, os.X_OK):
        raise PushRefused('Configured client hooks require a separate publishing route')
    head = git(['rev-parse', '--verify', 'HEAD^{commit}'], capture=True)
    if not SHA.fullmatch(head):
        raise PushRefused('Could not validate the commit to publish')
    objects = git(['rev-parse', '--path-format=absolute', '--git-path', 'objects'], capture=True)
    if not objects.endswith(b'\n') or b'\n' in objects[:-1] or b'\r' in objects or b':' in objects:
        raise PushRefused('Could not validate local Git objects')
    obj = Path(os.fsdecode(objects[:-1]))
    if not obj.is_absolute() or not obj.is_dir():
        raise PushRefused('Could not validate local Git objects')
    try:
        secret = Path(credential_file).resolve(strict=True)
        if not secret.is_file() or secret.stat().st_mode & 0o077:
            raise PushRefused('Private credential file required')
        with tempfile.TemporaryDirectory(prefix='safe-publish-') as tmp:
            # A fresh bare Git context makes the HTTPS transport independent of
            # local helpers, config, URL rewrites, and tracking entries. The
            # caller's already-created commit and files are not modified.
            _git(['init', '--bare', '--quiet', '--template='], tmp, env, run=run)
            helper = Path(tmp) / 'askpass'
            helper.write_text(ASKPASS, encoding='utf-8')
            helper.chmod(0o700)
            child = dict(env, GIT_ASKPASS=str(helper), PUBLISH_CREDENTIAL_FILE=str(secret),
                         GIT_ALTERNATE_OBJECT_DIRECTORIES=str(obj))
            _git(['-c', 'credential.helper=', '-c', 'credential.useHttpPath=false',
                  '-c', 'http.followRedirects=false', 'push', '--porcelain', expected_url,
                  head.decode('ascii').strip() + ':' + branch_ref], tmp, child, run=run)
    except (OSError, UnicodeError, ValueError):
        raise PushRefused('Private credential or publishing workspace unavailable') from None


class SafeParser(argparse.ArgumentParser):
    def error(self, _message):
        self.exit(2, 'Invalid publishing command; use --help for accepted options\n')


def main(argv=None):
    parser = SafeParser(description=__doc__)
    parser.add_argument('--repo', type=Path, required=True)
    parser.add_argument('--origin', required=True)
    parser.add_argument('--branch-ref', required=True)
    parser.add_argument('--credential-file', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        publish_head(args.repo, args.origin, args.branch_ref, args.credential_file)
    except PushRefused as error:
        print(str(error), file=sys.stderr)
        return 1
    except (OSError, ValueError, RuntimeError):
        print('Publishing refused; no Git output was emitted', file=sys.stderr)
        return 1
    print('Git accepted the non-forced branch push')
    return 0


if __name__ == '__main__':
    sys.exit(main())
