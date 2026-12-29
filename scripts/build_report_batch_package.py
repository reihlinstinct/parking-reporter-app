"""Build a general approved-report batch package from local files. Offline, data only.

Spec JSON: {"cases": [{"report": {reportId, text, subjectCode, streetCode, streetName, houseNumber,
locationDescription, coordinateX, coordinateY[, plate, plateClass]},
"originals": ["path", ...], "outgoing": ["path", ...]}],
"sharedOriginals": [{"originalSha256": "<64 hex>", "cases": [<index>, ...],
"outgoingSha256": "<64 hex>" (optional)}, ...]  (top-level key optional)}
Originals are the user's untouched files (JPEG or PNG, hashed as they are, never converted).
Outgoing files are the approved sanitized JPEGs in the same order. A sharedOriginals entry is
the ONLY way two cases may name the same untouched original (distinct vehicles in one frame,
no cropping or re-encoding): every named case index must lead with that original and name a
distinct non-empty plate. outgoingSha256 declares that the one approved sanitized JPEG of the
shared frame is shared too - it must then be the leading outgoing photo of every named case;
without it, outgoing photos stay unique across the batch. A spec with sharedOriginals writes a
version-2 head; an ordinary spec keeps version 1, readable by validators that predate groups.
A matching regular-plate display token is converted to digits before preflight and hashing.
The written package is read back through the same validator the worker uses, so a package that
would be refused is refused here, before any encryption or upload. The caller encrypts and
pins the outer file separately. No credentials, private data or network are involved in this tool.
"""
import hashlib
import json
from pathlib import Path
import re
import sys
import unicodedata
import zipfile

from approved_report import JPEG_MAGIC, PNG_MAGIC, MAX_OUTGOING, MAX_ORIGINAL
from approved_report_batch import LIMIT, validate_batch_package
from approved_report_preflight import validate_reports
from live_batch_input import need
from outgoing_photo_limits import check_bridge_limits

H = lambda data: hashlib.sha256(data).hexdigest()


def _normalize_regular_plate_mention(report):
    # Only the standard display of this case's exact structured plate may be changed.
    # In particular, do not turn a substring of a larger dash-separated ID into a match.
    plate, text = report.get('plate'), report.get('text')
    if report.get('plateClass', 'regular') != 'regular' or not isinstance(text, str):
        return
    if not isinstance(plate, str) or not re.fullmatch(r'[0-9]{7,8}', plate):
        return
    first = 2 if len(plate) == 7 else 3
    last = first + (3 if len(plate) == 7 else 2)
    display = '-'.join((plate[:first], plate[first:last], plate[last:]))
    # A combining mark may be the nearest code point of an adjacent word.
    def adjacent(char):
        return unicodedata.category(char)[0] in 'LMN' or char in '-\u05BE\u2010\u2011\u2012\u2013\u2014\u2015\u2212'

    def replace(match):
        start, end = match.span()
        if (start and adjacent(text[start - 1])) or (end < len(text) and adjacent(text[end])):
            return match.group()
        return plate

    report['text'] = re.sub(re.escape(display), replace, text)


def build(spec, out_path, base=Path('.')):
    reports = []
    cases = spec.get('cases') if isinstance(spec, dict) and set(spec) in (
        {'cases'}, {'cases', 'sharedOriginals'}) else None
    need(isinstance(cases, list) and 1 <= len(cases) <= LIMIT, 'case list invalid')
    entries, pins = {}, []
    for index, item in enumerate(cases):
        need(isinstance(item, dict) and set(item) == {'report', 'originals', 'outgoing'}, 'case spec invalid')
        originals, outgoing = item['originals'], item['outgoing']
        need(isinstance(originals, list) and isinstance(outgoing, list) and bool(originals) and
             len(originals) == len(outgoing) and all(isinstance(p, str) for p in originals + outgoing),
             'original/outgoing pairing invalid')
        original_data, outgoing_data = [], []
        for path in originals:
            data = (Path(base) / path).read_bytes()
            need(0 < len(data) <= MAX_ORIGINAL, 'original size invalid')
            need(data.startswith(JPEG_MAGIC) or data.startswith(PNG_MAGIC), 'original must be JPEG or PNG')
            original_data.append(data)
        for path in outgoing:
            data = (Path(base) / path).read_bytes()
            need(0 < len(data) <= MAX_OUTGOING and data.startswith(JPEG_MAGIC), 'outgoing must be an approved JPEG')
            check_bridge_limits(data)  # bridge size, side and pixel limits, before anything is built
            outgoing_data.append(data)
        report = dict(item['report'])
        _normalize_regular_plate_mention(report)
        need('photos' not in report, 'photos are derived, not supplied')
        report['photos'] = [dict(path=f'photos/approved-{i + 1}.jpg', sha256=H(d)) for i, d in enumerate(outgoing_data)]
        reports.append(report)
        manifest = dict(schemaVersion=1, report=report, originals=[
            dict(path=f'originals/photo-{i + 1}.' + ('png' if d.startswith(PNG_MAGIC) else 'jpg'), sha256=H(d))
            for i, d in enumerate(original_data)])
        raw = json.dumps(manifest, ensure_ascii=False, sort_keys=True).encode()
        prefix = f'cases/{index:03d}/'
        entries[prefix + 'trial.json'] = raw
        for meta, data in zip(manifest['originals'], original_data): entries[prefix + meta['path']] = data
        for meta, data in zip(report['photos'], outgoing_data): entries[prefix + meta['path']] = data
        pins.append(dict(trialSha256=H(raw), originalSha256=H(original_data[0]), outgoingSha256=H(outgoing_data[0])))
    # Version 2 marks the group-aware contract; version 1 stays exactly the historical shape.
    head = dict(schemaVersion=2 if 'sharedOriginals' in spec else 1, cases=pins)
    if 'sharedOriginals' in spec:
        # Copied verbatim and fully verified against the actual manifests by the worker
        # validator re-read below; never trusted or repaired here.
        head['sharedOriginals'] = spec['sharedOriginals']
    entries['manifest.json'] = json.dumps(head, sort_keys=True).encode()
    # Shared production-JVM semantics before any package is written or published.
    validate_reports(reports)
    out = Path(out_path)
    need(not out.exists(), 'refusing to overwrite an existing package')
    # 'x' makes the no-overwrite guarantee atomic: no check-then-open window.
    with zipfile.ZipFile(out, 'x', zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(entries): archive.writestr(name, entries[name])
    try:
        validate_batch_package(out)  # same validator as the worker
    except BaseException:
        out.unlink()
        raise
    return dict(path=str(out), sha256=H(out.read_bytes()), cases=len(pins), pins=pins)


def main(argv):
    need(len(argv) == 2, 'usage: build_report_batch_package.py SPEC.json OUT.zip')
    spec_path = Path(argv[0])
    result = build(json.loads(spec_path.read_text(encoding='utf-8')), argv[1], spec_path.parent)
    print(json.dumps(dict(package=result['path'], sha256=result['sha256'], cases=result['cases'])))
    return 0


if __name__ == '__main__': raise SystemExit(main(sys.argv[1:]))
