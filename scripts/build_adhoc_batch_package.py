"""Build a canonical ad-hoc approved-batch inner ZIP from local files. Offline, data only.

Spec JSON: {"cases": [{"trial": "path/trial.json", "original": "path/original.jpg",
"outgoing": "path/approved.jpg"}, ...]} with 1..LIMIT cases. Paths are local input
files; only their bytes enter the package, never their names.

The writer emits files only (never directory entries), in a fixed order
(cases/000/trial.json, cases/000/original.jpg, cases/000/photos/approved.jpg, ...,
manifest.json last), deflated. Each source file is read twice: once to compute the
manifest pins and once at write time, so a file that changes on disk mid-build is
refused instead of packaged. Every case's trial identity is parsed through
approved_case_batch.prepare and bound to the hashed original/outgoing bytes before
anything is written. The finished package is read back through
approved_batch_package.validate - the same validator the worker runs - so a package
the worker would refuse is refused here, before any encryption or upload.
No credentials, private data or network are involved in this tool.
"""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import zipfile

from approved_batch_package import validate, MAX_BYTES
from approved_case_batch import LIMIT, prepare
from live_batch_input import need

MAX_TRIAL = 65536
MAX_ORIGINAL = 25 * 1024 * 1024
MAX_OUTGOING = 1100000
JPEG_MAGIC = b'\xff\xd8'
EPOCH = (1980, 1, 1, 0, 0, 0)

H = lambda data: hashlib.sha256(data).hexdigest()


def resolve_input(base, name):
    """A spec path names a regular file lexically under base: no absolute paths,
    no '..' and no symlink component. The resolved path must equal the lexical
    one, so a symlink anywhere in the chain refuses instead of escaping."""
    need(isinstance(name, str) and 0 < len(name) <= 200, 'case path invalid')
    rel = Path(name)
    need(not rel.is_absolute() and '..' not in rel.parts, 'case path escapes base')
    lexical = Path(base).resolve().joinpath(*rel.parts)
    target = lexical.resolve()
    need(target == lexical, 'case path symlink refused')
    need(target.is_file() and not target.is_dir(), 'case file invalid')
    return target


def read_case(base, item):
    need(isinstance(item, dict) and set(item) == {'trial', 'original', 'outgoing'} and
         all(isinstance(item[k], str) for k in ('trial', 'original', 'outgoing')),
         'case spec invalid')
    data = {}
    for key, limit in [('trial', MAX_TRIAL), ('original', MAX_ORIGINAL), ('outgoing', MAX_OUTGOING)]:
        data[key] = resolve_input(base, item[key]).read_bytes()
        need(0 < len(data[key]) <= limit, 'case file size invalid')
    need(data['outgoing'].startswith(JPEG_MAGIC), 'case outgoing JPEG refused')
    return data


def check_case(data):
    """Parse the trial through the batch path and bind it to the exact photo bytes."""
    pin = dict(trialSha256=H(data['trial']), originalSha256=H(data['original']),
               outgoingSha256=H(data['outgoing']))
    parsed = prepare([dict(trial=data['trial'], jsonSha256=pin['trialSha256'])])[0]
    need(parsed['originalSha256'] == pin['originalSha256'] and
         parsed['outgoingSha256'] == pin['outgoingSha256'], 'case identity refused')
    return pin


def build(spec, out_path, base=Path('.')):
    cases = spec.get('cases') if isinstance(spec, dict) and set(spec) == {'cases'} else None
    need(isinstance(cases, list) and 1 <= len(cases) <= LIMIT, 'case list invalid')
    for item in cases:
        need(isinstance(item, dict) and set(item) == {'trial', 'original', 'outgoing'} and
             all(isinstance(item[k], str) for k in ('trial', 'original', 'outgoing')),
             'case spec invalid')
    inputs = {resolve_input(base, item[k]) for item in cases for k in ('trial', 'original', 'outgoing')}
    need(Path(out_path).resolve() not in inputs, 'output aliases an input')
    first = [read_case(base, item) for item in cases]
    pins = [check_case(data) for data in first]
    manifest = json.dumps(dict(schemaVersion=1, cases=pins), separators=(',', ':')).encode()
    need(len(manifest) <= MAX_TRIAL, 'manifest size invalid')
    out_path = Path(out_path)
    # Stage beside the output and rename atomically. A hard link can give the
    # output pathname the same inode as an input even when the resolved paths
    # differ; os.replace unlinks the old pathname and puts a fresh inode in its
    # place, so the input's bytes survive under its own name.
    fd, tmp_name = tempfile.mkstemp(dir=out_path.parent, prefix=out_path.name + '.',
                                    suffix='.tmp')
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, 'wb') as raw:
            with zipfile.ZipFile(raw, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
                for i, item in enumerate(cases):
                    # Second read: the bytes written must still match the manifest pins.
                    data = read_case(base, item)
                    need(check_case(data) == pins[i], 'case changed during build')
                    for name in ('trial.json', 'original.jpg', 'photos/approved.jpg'):
                        key = {'trial.json': 'trial', 'original.jpg': 'original',
                               'photos/approved.jpg': 'outgoing'}[name]
                        info = zipfile.ZipInfo(f'cases/{i:03d}/' + name, date_time=EPOCH)
                        info.compress_type = zipfile.ZIP_DEFLATED
                        archive.writestr(info, data[key])
                info = zipfile.ZipInfo('manifest.json', date_time=EPOCH)
                info.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(info, manifest)
        need(tmp_path.stat().st_size <= MAX_BYTES, 'batch ZIP size refused')
        # Round-trip through the worker validator before anything leaves this tool.
        validate(tmp_path)
        os.replace(tmp_path, out_path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise
    return out_path


if __name__ == '__main__':
    import sys
    need(len(sys.argv) == 3, 'usage: build_adhoc_batch_package.py SPEC_JSON OUT_ZIP')
    spec = json.loads(Path(sys.argv[1]).read_text())
    build(spec, Path(sys.argv[2]), base=Path(sys.argv[1]).parent)
    print('ADHOC_BATCH_PACKAGE_BUILT')
