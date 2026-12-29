"""Credential-safe Git reads for local publishing tools.

Never accepts a token in argv or a remote URL. The caller supplies a private
credential-file path through the child environment. Failures have a fixed
message: neither Git output nor subprocess exceptions cross this boundary.
Success returns no data; this helper currently checks reachability/authentication only.
Inherited GIT_* tracing variables are removed before the child starts.
"""
# push-guard: detector - this module spells the token prefixes out on purpose.
import os
from pathlib import Path
import re
import subprocess
import tempfile


class GitOperationFailed(RuntimeError):
    pass


def authenticated_git_read(arguments, credential_file, *, run=subprocess.run):
    # Deliberately small read-only surface. Publishing writes need their own
    # reviewed caller and are not implied by this helper.
    if not isinstance(arguments, (list, tuple)) or not arguments:
        raise GitOperationFailed('Git read refused')
    if arguments[0] != 'ls-remote':
        raise GitOperationFailed('Git read refused')
    allowed_remote = re.compile(r'https://github\.com/reihlinstinct/[A-Za-z0-9_.-]+(?:\.git)?\Z')
    if len(arguments) not in (2, 3) or not isinstance(arguments[1], str) or not allowed_remote.fullmatch(arguments[1]):
        raise GitOperationFailed('Git remote refused')
    if len(arguments) == 3 and (not isinstance(arguments[2], str) or
            not re.fullmatch(r'(?:HEAD|refs/(?:heads|tags)/[A-Za-z0-9_./-]+|[0-9a-f]{40})', arguments[2]) or
            '..' in arguments[2]):
        raise GitOperationFailed('Git ref refused')
    if any(not isinstance(v, str) or '@' in v or '\n' in v or '\r' in v
           or 'github_pat_' in v or re.search(r'gh[pousr]_', v)
           for v in arguments):
        raise GitOperationFailed('Git arguments refused')
    secret = Path(credential_file)
    if not secret.is_file() or secret.stat().st_mode & 0o077:
        raise GitOperationFailed('Private credential file required')
    with tempfile.TemporaryDirectory(prefix='git-auth-') as temp:
        helper = Path(temp) / 'askpass.py'
        helper.write_text('''#!/usr/bin/env python3
import os, pathlib, sys
if 'username' in sys.argv[-1].lower():
    print('x-access-token')
else:
    sys.stdout.write(pathlib.Path(os.environ['PUBLISH_CREDENTIAL_FILE']).read_text().strip() + '\\n')
''')
        helper.chmod(0o700)
        env = dict(os.environ, GIT_ASKPASS=str(helper), GIT_TERMINAL_PROMPT='0',
                   PUBLISH_CREDENTIAL_FILE=str(secret.resolve()),
                   GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
        for name in list(env):
            if name.startswith('GIT_') and name not in {
                    'GIT_ASKPASS', 'GIT_TERMINAL_PROMPT', 'GIT_CONFIG_GLOBAL', 'GIT_CONFIG_SYSTEM'}:
                env.pop(name)
        try:
            result = run(['git', '-c', 'credential.helper=', '-c', 'core.hooksPath=/dev/null', *arguments],
                         env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         cwd=temp, timeout=120, check=False)
            if result.returncode:
                raise GitOperationFailed('Authenticated Git read failed')
        except Exception:
            raise GitOperationFailed('Authenticated Git read failed') from None
