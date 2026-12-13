"""Verify a release candidate using freshly fetched local main and tags."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import sys


def git(*args):
    return subprocess.run(['git', *args], text=True, capture_output=True, check=True).stdout.strip()


def verify(directory):
    manifest = (directory / 'candidate.txt').read_text(encoding='utf-8').splitlines()
    if len(manifest) != 6:
        raise ValueError('Unexpected manifest shape')
    fields = {}
    for key, line in zip(('source_sha', 'baseline_tag', 'baseline_commit', 'version_tag'), manifest):
        prefix, sep, value = line.partition('=')
        if not sep or prefix != key:
            raise ValueError('Unexpected manifest field')
        fields[key] = value
    version_pattern = r'v[0-9]+\.[0-9]+\.[0-9]+'
    for key in ('baseline_tag', 'version_tag'):
        if not re.fullmatch(version_pattern, fields[key]):
            raise ValueError('Invalid version tag')
    for key in ('source_sha', 'baseline_commit'):
        if not re.fullmatch(r'[0-9a-f]{40}', fields[key]):
            raise ValueError('Invalid commit identity')
    source = git('rev-parse', '--verify', 'HEAD^{commit}')
    if fields['source_sha'] != source:
        raise ValueError('Source SHA changed')
    baseline = git('describe', '--tags', '--abbrev=0', '--match=v[0-9]*', source)
    if fields['baseline_tag'] != baseline:
        raise ValueError('Reachable baseline tag changed')
    if fields['baseline_commit'] != git('rev-parse', '--verify', f'refs/tags/{baseline}^{{commit}}'):
        raise ValueError('Baseline tag resolves to a different commit')
    if git('tag', '--list', fields['version_tag']):
        raise ValueError('Candidate version tag already exists')
    for name, line in zip(('version.patch', 'notes.md'), manifest[4:]):
        digest = hashlib.sha256((directory / name).read_bytes()).hexdigest()
        if line != f'{digest}  {name}':
            raise ValueError(f'Checksum mismatch for {name}')
    return source, fields['baseline_commit'], fields['version_tag']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    try:
        print(*verify(parser.parse_args().directory))
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print(f'Candidate rejected: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
