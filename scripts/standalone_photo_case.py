"""Inactive photo-bearing single-case composition. No CLI, workflow or defaults.

Builds only on the reviewed V2 intake, controller and encrypted durable
journal. The caller-supplied verifier authenticates the protected run, the
one-run owner approval, the immutable provenance root of the original, the
user-selected input package and the exact approved outbound bytes. A photo
digest, prior receipt or journal row is never itself permission.
"""
from dataclasses import dataclass
import hashlib
import json
import re

from live_batch_api import run_api_batch
from live_batch_input import digest, need, validate_zip
from live_batch_persistence import DurableBatchJournal


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


@dataclass(frozen=True)
class ExactPhotoBinding:
    source_commit: str
    private_commit: str
    provenance_ref: str
    ciphertext_sha256: str
    zip_sha256: str
    directory_sha256: str
    policy_sha256: str
    subject_code: str
    report_id: str
    text_sha256: str
    original_sha256: str
    selected_sha256: str
    outbound_sha256: str
    admission_mode: str
    logical_issue_sha256: str
    effective_sha256: str

    def commitment(self):
        return _sha(b'photo-single-create-v6\0' + _canonical(vars(self)))


class _AdmissionJournal:
    """Forwards the durable journal; injects only the recomputed admission."""

    def __init__(self, journal, reuse_origins, issue_keys, origins):
        self._journal = journal
        self._reuse_origins = reuse_origins
        self._issue_keys = issue_keys
        self._origins = origins

    def __getattr__(self, name):
        return getattr(self._journal, name)

    def reserve(self, manifest):
        return self._journal.reserve(manifest, reuse_origins=self._reuse_origins,
                                     logical_issue_keys=self._issue_keys, origins=self._origins)


def _validate_fixed_inputs(source_commit, private_commit, provenance_ref,
                           ciphertext_sha256, category, topic_policy):
    for value in (source_commit, private_commit, provenance_ref):
        need(isinstance(value, str) and re.fullmatch('[0-9a-f]{40}', value) is not None
             and value != '0' * 40, 'immutable commits and provenance root required')
    digest(ciphertext_sha256)
    need(ciphertext_sha256 != '0' * 64, 'ciphertext digest required')
    need(isinstance(category, str) and re.fullmatch('[0-9]{1,10}', category) is not None,
         'invalid category identity')
    # Exactly the one trusted topic for this case: a whole policy map is
    # refused here rather than silently picking an entry out of it.
    need(isinstance(topic_policy, dict) and set(topic_policy) == {category}, 'one trusted topic required')
    rule = topic_policy[category]
    # Same rule schema the V2 derive path reads (live_batch_derive.validate_manifest):
    # names and plateRequired are required, photoOptional is the one accepted
    # extra key, and this photo-bearing path additionally requires plate-free.
    need(isinstance(rule, dict) and {'names', 'plateRequired'} <= set(rule)
         <= {'names', 'plateRequired', 'photoOptional'}
         and isinstance(rule['names'], list)
         and all(isinstance(name, str) for name in rule['names'])
         and rule['plateRequired'] is False
         and ('photoOptional' not in rule or type(rule['photoOptional']) is bool),
         'explicit plate-free topic authority required')
    return _canonical(topic_policy)


def prepare_photo_case(zip_path, *, source_commit, private_commit, provenance_ref,
                       ciphertext_sha256, zip_sha256, directory_sha256, category,
                       topic_policy, original_sha256, selected_sha256, outbound_sha256):
    """Prepare the private binding; the ZIP photo IS the approved outbound.

    original_sha256 + provenance_ref bind the immutable original evidence,
    selected_sha256 the exact bytes the user selected, and outbound_sha256 the
    approved redacted/normalized output; the protected original/selection/
    outgoing relationship is authenticated by the verifier through this
    commitment, never inferred here. zip_sha256 binds the user-selected input
    package. No bytes are transformed here and no link is followed.
    """
    policy_bytes = _validate_fixed_inputs(source_commit, private_commit, provenance_ref,
                                          ciphertext_sha256, category, topic_policy)
    digest(original_sha256)
    digest(selected_sha256)
    digest(outbound_sha256)
    manifest = validate_zip(zip_path, zip_sha256, {category}, directory_sha256,
                            topic_policy=json.loads(policy_bytes))
    need(manifest.get('schemaVersion') == 2 and len(manifest['reports']) == 1,
         'expected one V2 author report')
    report = manifest['reports'][0]
    need(report['subjectCode'] == category and report['plate'] == '',
         'expected standalone plate-free report')
    need(len(report['photos']) == 1 and report['photos'][0]['sha256'] == outbound_sha256,
         'package must carry exactly the approved outbound photo')
    # Stable canonical identity: exact coordinates and the immutable original
    # evidence only. Directory re-exports, wording and derivative bytes cannot
    # move it; two approved derivatives of one original are one logical issue.
    logical_issue = _sha(b'logical-issue-v3\0' + _canonical(dict(
        subjectCode=category, latitude='%.6f' % report['latitude'],
        longitude='%.6f' % report['longitude'], original=original_sha256)))
    fixed = dict(source_commit=source_commit, private_commit=private_commit,
                 provenance_ref=provenance_ref, ciphertext_sha256=ciphertext_sha256,
                 zip_sha256=zip_sha256, directory_sha256=directory_sha256,
                 policy_sha256=_sha(policy_bytes), subject_code=category,
                 report_id=report['reportId'], text_sha256=report['textSha256'],
                 original_sha256=original_sha256, selected_sha256=selected_sha256,
                 outbound_sha256=outbound_sha256,
                 logical_issue_sha256=logical_issue,
                 effective_sha256=_sha(_canonical(manifest)))
    return manifest, report, fixed


def run_photo_case(zip_path, *, journal, api, verify_approval=None, **fixed_inputs):
    """Execute only with an explicitly supplied trusted verifier and durable journal.

    Admission mode is recomputed from actual journal history, not asserted by
    the caller: fresh only with no prior evidence; reuse only with completed
    or historical provenance for the exact outbound digest, admitted for this
    one case and this one photo. The verifier is called with the phases
    `admission` and `before_create` and receives the full binding including
    the recomputed mode and logical-issue identity.
    """
    need(callable(verify_approval), 'protected photo-bearing caller is inactive')
    need(type(journal) is DurableBatchJournal, 'encrypted durable journal required')
    need(api is not None, 'photo-bearing port required')
    manifest, report, fixed = prepare_photo_case(zip_path, **fixed_inputs)
    # Read the pinned package once at admission and hold the verified outbound
    # bytes; the connector consumes exactly these bytes, never a re-opened
    # path or a descriptor whose target could have changed after hashing.
    import io as _io
    import zipfile as _zipfile
    from live_batch_input import MAX_ARCHIVE_BYTES, MAX_EXPANDED_BYTES
    photo_path = report['photos'][0]['path']
    with open(zip_path, 'rb') as stream:
        payload = stream.read(MAX_ARCHIVE_BYTES + 1)
    need(len(payload) <= MAX_ARCHIVE_BYTES, 'package bytes exceed bound')
    need(_sha(payload) == fixed['zip_sha256'], 'package bytes changed after validation')
    with _zipfile.ZipFile(_io.BytesIO(payload)) as archive:
        entry = archive.getinfo(photo_path)
        need(0 < entry.file_size <= MAX_EXPANDED_BYTES, 'outbound photo exceeds bound')
        held_outbound = archive.read(photo_path)
    need(len(held_outbound) == entry.file_size
         and _sha(held_outbound) == fixed['outbound_sha256'], 'outbound photo bytes refused')
    # Admission never depends on the derivative's identity: provenance is the
    # immutable original's history (or the exact bytes), not this derivative.
    need(journal.photo_history(fixed['outbound_sha256']) != 'pending',
         'earlier same-photo case still in flight; reconcile first')
    origin_history = journal.photo_origin_history(fixed['original_sha256'])
    need(origin_history != 'pending', 'earlier same-original case still in flight; reconcile first')
    mode = 'fresh' if origin_history is None and journal.photo_history(fixed['outbound_sha256']) is None else 'reuse'
    exact = ExactPhotoBinding(admission_mode=mode, **fixed)

    def check(phase):
        confirmed = verify_approval(exact, phase)
        need(isinstance(confirmed, str) and confirmed == exact.commitment(),
             'protected exact approval unavailable')

    check('admission')
    need(_sha(_canonical(manifest)) == exact.effective_sha256, 'effective report binding changed')

    def guarded_create(value):
        check('before_create')
        return api.create(value)

    class Port:
        def preflight(self, reports):
            return api.preflight(reports)

        def create(self, value):
            return guarded_create(value)

        def attach(self, case, value, photo):
            # Final attachment consumes the same verified immutable bytes that
            # admission hashed; no descriptor/path is re-opened afterwards.
            need(photo.get('sha256') == exact.outbound_sha256,
                 'outbound photo identity refused')
            need(bool(held_outbound) and _sha(held_outbound) == exact.outbound_sha256,
                 'outbound photo bytes refused')
            # The receiving connector gets the actual verified immutable payload,
            # not a descriptor it would have to resolve again.
            return api.attach(case, value, dict(photo, content=held_outbound))

    reuse = {exact.outbound_sha256: exact.original_sha256} if mode == 'reuse' else None
    wrapped = _AdmissionJournal(journal, reuse, {exact.report_id: exact.logical_issue_sha256},
                                {exact.outbound_sha256: exact.original_sha256})
    port = Port()
    port.verified_outbound = held_outbound
    run_api_batch(wrapped, manifest, port)
    need(journal.state(exact.report_id) == 'complete', 'durable single-case receipt unavailable')
    # Transport completion only; trusted caller must read back and disclose the
    # actual receipt under the separate reporting scope.
    return 'complete'
