"""Versioned one-case wrapper, validated through the existing general package validator."""
import json
from pathlib import Path
import tempfile
import zipfile

from approved_report import MAX_JSON, check_archive
from approved_report_batch import MAX_BATCH, validate_batch_package
from live_batch_input import need, no_duplicates


def validate_package(path):
    path=Path(path)
    need(0 < path.stat().st_size <= MAX_BATCH, 'followup package size refused')
    with zipfile.ZipFile(path) as archive:
        indexes=check_archive(archive, MAX_BATCH)
        need('manifest.json' in indexes and indexes['manifest.json'].file_size <= MAX_JSON,
             'followup head refused')
        head=json.loads(archive.read('manifest.json'), object_pairs_hook=no_duplicates)
        need(isinstance(head,dict) and set(head)=={'schemaVersion','cases','infrastructureFollowup'} and
             type(head['schemaVersion']) is int and head['schemaVersion']==3 and
             isinstance(head['cases'],list) and len(head['cases'])==1, 'followup schema refused')
        link=head['infrastructureFollowup']
        need(isinstance(link,dict) and set(link)=={'parent','link'}, 'followup declaration refused')
        # Reuse all original byte/hash/JPEG/path/manifest checks without weakening ordinary readers.
        with tempfile.TemporaryDirectory(prefix='followup-validated-') as tmp:
            target=Path(tmp)/'case.zip'
            with zipfile.ZipFile(target,'x',zipfile.ZIP_DEFLATED) as out:
                for name in indexes:
                    data=(json.dumps(dict(schemaVersion=1,cases=head['cases'])).encode()
                          if name=='manifest.json' else archive.read(name))
                    out.writestr(name,data)
            values=validate_batch_package(target)
    return (*values,link)
