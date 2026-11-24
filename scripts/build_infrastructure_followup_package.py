"""Offline version3 builder. Data only; no credentials, claim edits or municipal effects."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import zipfile

from build_report_batch_package import build as build_normal
from infrastructure_followup_package import validate_package
from live_batch_input import need


def build(spec, out_path, base=Path('.')):
    need(isinstance(spec,dict) and set(spec)=={'cases','infrastructureFollowup'} and
         isinstance(spec['cases'],list) and len(spec['cases'])==1, 'one followup spec required')
    out=Path(out_path)
    need(not out.exists(), 'followup package exists')
    with tempfile.TemporaryDirectory(prefix='build-followup-') as tmp:
        normal=Path(tmp)/'normal.zip'
        build_normal(dict(cases=spec['cases']),normal,base)
        with zipfile.ZipFile(normal) as source,zipfile.ZipFile(out,'x',zipfile.ZIP_DEFLATED) as target:
            for name in source.namelist():
                data=source.read(name)
                if name=='manifest.json':
                    head=json.loads(data);head.update(schemaVersion=3,infrastructureFollowup=spec['infrastructureFollowup'])
                    data=json.dumps(head,sort_keys=True).encode()
                target.writestr(name,data)
    try:validate_package(out)
    except BaseException:
        out.unlink();raise
    return dict(path=str(out),sha256=hashlib.sha256(out.read_bytes()).hexdigest(),cases=1)


if __name__=='__main__':
    need(len(sys.argv)==3,'usage: build_infrastructure_followup_package.py SPEC.json OUT.zip')
    path=Path(sys.argv[1]);print(json.dumps(build(json.loads(path.read_text()),sys.argv[2],path.parent)))
