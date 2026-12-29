"""Dependency-only cache identity. Never cache build outputs or installed app data."""
import hashlib
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
VERSION = re.compile(rb'(?m)^(\s*version(?:Code|Name)\s*=\s*)(?:[0-9]+|"[^"\r\n]*")(\s*)$')


def digest(files):
    value = hashlib.sha256()
    for name, data in sorted(files):
        for part in (name.encode(), data):
            value.update(len(part).to_bytes(8, 'big'))
            value.update(part)
    return value.hexdigest()


def identity(root=ROOT):
    required = ['settings.gradle.kts', 'build.gradle.kts', 'gradle.properties',
                'gradle/wrapper/gradle-wrapper.properties', 'gradle/wrapper/gradle-wrapper.jar']
    inputs = [(name, (root/name).read_bytes()) for name in required]
    inputs += [(str(p.relative_to(root)), p.read_bytes()) for p in sorted((root/'gradle').rglob('*'))
               if p.is_file() and str(p.relative_to(root)) not in required]
    compatible = digest(inputs)
    app = (root/'app/build.gradle.kts').read_bytes()
    matches = VERSION.findall(app)
    if len(matches) != 2 or {x[0].strip().split(b'=')[0].strip() for x in matches} != {b'versionCode', b'versionName'}:
        raise ValueError('expected exactly one literal app versionCode and versionName')
    normalized = VERSION.sub(lambda m: m[1] + b'<release-metadata>' + m[2], app)
    return compatible, digest(inputs + [('app/build.gradle.kts', normalized)])


if __name__ == '__main__':
    compatible, exact = identity()
    with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
        output.write('compatibility=' + compatible + '\nexact=' + exact + '\n')
    print('Computed dependency-only identity; app release metadata excluded.')
