"""Shared offline production-JVM admission before package publication.

No plate regex or transport credentials here. The compiled production payload
validator owns category/address/text/plate semantics. Fail closed if unavailable.
"""
import json
import os
from pathlib import Path
import subprocess

from live_batch_input import need


def validate_reports(reports, classpath=None, java='java', runner=subprocess.run):
    cp_path = Path(__file__).resolve().parents[1] / 'app/build/batch-bridge/classpath.txt'
    raw = json.dumps(reports, ensure_ascii=False, allow_nan=False).encode()
    need(len(raw) <= 1_048_576, 'offline preflight request too large')
    # Deliberately do not inherit tokens, reporter identity or municipal credentials.
    env = {key: os.environ[key] for key in ('PATH', 'JAVA_HOME') if key in os.environ}
    env.update(LANG='C.UTF-8', LC_ALL='C.UTF-8')
    try:
        try:
            cp = cp_path.read_text(encoding='utf-8').strip() if classpath is None else classpath
        except UnicodeDecodeError:
            raise ValueError('offline production preflight unavailable') from None
        need(isinstance(cp, str) and bool(cp), 'offline production preflight unavailable')
        result = runner([java, '-cp', cp,
                         'io.github.reihlinstinct.reporter.municipal.ApprovedReportPreflight'],
                        input=raw, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                        timeout=30, env=env)
        need(result.returncode == 0 and result.stdout == b'APPROVED_REPORT_PREFLIGHT_PASS\n',
             'offline production preflight refused')
    except (OSError, subprocess.TimeoutExpired):
        raise ValueError('offline production preflight unavailable') from None
