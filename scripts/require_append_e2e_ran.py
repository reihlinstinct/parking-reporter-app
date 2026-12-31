#!/usr/bin/env python3
"""Fail when the camera append e2e suite did not actually run (issue 1213).

The append suite is allowed to skip on an emulator image whose camera never appears, but
it must not skip on every leg: a green run that skipped it everywhere reads as coverage
while nothing was exercised. This reads the raw `am instrument -r` output and requires the
named test to reach a passed record, not a skip, an assumption failure or a crash.
"""
import argparse
import re
import sys

TARGET_CLASS = 'io.github.reihlinstinct.reporter.CameraAppendE2eTest'
TARGET_TEST = 'cameraShotIsAddedToTheSameReportAndClaimed'

# AndroidJUnitRunner status codes: 1 start, 0 ok, -1 error, -2 failure, -3 ignored,
# -4 assumption failure (the shape assumeTrue produces).
CODES = {'0': 'passed', '-1': 'error', '-2': 'failure', '-3': 'ignored', '-4': 'assumption-failure'}

CLASS_LINE = re.compile(r'INSTRUMENTATION_STATUS: class=(\S+)')
TEST_LINE = re.compile(r'INSTRUMENTATION_STATUS: test=(\S+)')
CODE_LINE = re.compile(r'INSTRUMENTATION_STATUS_CODE: (-?\d+)')


def outcomes(lines):
    """Map (class, test) to the status codes seen, in order.

    A record closes at its terminal code (anything but the `1` start code), so a later
    code that arrives with no class/test of its own can never be credited to the test
    that just finished, and a new class never inherits the previous class's test name.
    The start code keeps the record open: `am instrument -r` may emit the start and the
    terminal code for one test without repeating its class and test lines.
    """
    seen = {}
    current_class = current_test = None
    for line in lines:
        match = CLASS_LINE.search(line)
        if match:
            current_class = match.group(1)
            current_test = None
            continue
        match = TEST_LINE.search(line)
        if match:
            current_test = match.group(1)
            continue
        match = CODE_LINE.search(line)
        if match and current_class and current_test:
            seen.setdefault((current_class, current_test), []).append(match.group(1))
            if match.group(1) != '1':
                current_test = None
    return seen


def verdict(seen, target_class=TARGET_CLASS, target_test=TARGET_TEST):
    """Return (ok, message) for the target test in one instrumentation output."""
    codes = seen.get((target_class, target_test))
    if not codes:
        return False, (f'{target_class}.{target_test} did not run: the append path was not exercised '
                       'on this leg (issue 1213)')
    final = codes[-1]
    if final == '0':
        return True, f'{target_class}.{target_test} ran and passed'
    return False, (f'{target_class}.{target_test} did not pass: '
                   f'{CODES.get(final, "status " + final)} (issue 1213)')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--instrumentation', required=True,
                        help='raw output of am instrument -r')
    parser.add_argument('--class', dest='target_class', default=TARGET_CLASS)
    parser.add_argument('--test', dest='target_test', default=TARGET_TEST)
    args = parser.parse_args(argv)
    try:
        with open(args.instrumentation, encoding='utf-8', errors='replace') as handle:
            seen = outcomes(handle)
    except OSError as error:
        print(f'append-ran: cannot read {args.instrumentation} ({error.strerror})', file=sys.stderr)
        return 2
    ok, message = verdict(seen, args.target_class, args.target_test)
    print(('append-ran: ' if ok else 'append-ran: FAILED: ') + message)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
