"""Inactive core for ONE bollard request evidenced by a completed parking report.

No production caller, package admission, history exception, credentials or network adapter.
The accepted original claim is read-only. A separate create-only store owns one fixed
followup slot per original, regardless of report ID, wording or future category changes.
A trusted caller must verify owner authority and authenticate the pinned parent snapshot;
a reference string or package field is not permission. Existing ordinary routes still hold
all reused photos. Integration needs separate review before this core can be activated.
"""
import copy
import re

from approved_report import canonical, normalize, perform, reserve
from live_batch_input import need
from supervised_api_trial import attachable_receipt

HEX40 = re.compile('[0-9a-f]{40}\\Z')
LINK_FIELDS = {'parentRevision', 'parentWebCase', 'purpose', 'authorityReference'}


def validate(parent, revision, manifest, link):
    """Inputs are authenticated by the future caller, never accepted from a claimed identity."""
    need(isinstance(revision, str) and HEX40.fullmatch(revision), 'parent revision refused')
    need(isinstance(parent, dict) and type(parent.get('schemaVersion')) is int and parent['schemaVersion'] == 1 and
         parent.get('state') == 'complete' and parent.get('photosAttached') is True and
         parent.get('municipalCreateAccepted') is True and parent.get('noReplay') is True and
         not parent.get('secondaryFinalizationFailed') and attachable_receipt(parent.get('case')),
         'completed parent required')
    original, _ = normalize(parent.get('manifest'))
    approved, frozen = normalize(manifest)
    source, target = original['report'], approved['report']
    need(len(original['originals']) == len(approved['originals']) == 1 and
         original['originals'] == approved['originals'], 'exact parent original required')
    need(original['report']['photos'] == target['photos'], 'exact approved parent photo required')
    need(source['subjectCode'] == '1145' and bool(source.get('plate')) and
         target['subjectCode'] == '1280' and not target.get('plate') and
         not target.get('plateClass'), 'bollard purpose refused')
    need(all(target[k] == source[k] for k in ('streetCode', 'streetName', 'houseNumber',
         'locationDescription', 'coordinateX', 'coordinateY')), 'same parent location required')
    need(target['reportId'] != source['reportId'] and target['text'] != source['text'],
         'distinct infrastructure report required')
    need(isinstance(link, dict) and set(link) == LINK_FIELDS and
         link['purpose'] == 'install_bollards' and link['parentRevision'] == revision and
         isinstance(link['authorityReference'], str) and 0 < len(link['authorityReference']) <= 200 and
         bool(link['authorityReference'].strip()) and
         link['parentWebCase'] == parent['case'].get('WebCaseIdInCRM') and
         isinstance(link['parentWebCase'], str) and bool(link['parentWebCase'].strip('0- ')),
         'parent link refused')
    return approved, frozen, original['originals'][0]['sha256']


class FollowupClaim:
    """Wrap a create-only/CAS port at the fixed original slot, never the parent claim port."""
    def __init__(self, port, original_sha, revision, parent, link, manifest):
        need(callable(getattr(port, 'save', None)), 'followup claim port required')
        self.port, self.poisoned = port, False
        self.binding = canonical(dict(originalSha256=original_sha, parentRevision=revision,
                                     parent=parent, link=link, manifest=manifest))
        self.frozen = canonical(manifest)

    def save(self, record):
        need(not self.poisoned, 'followup held after uncertainty')
        try:
            need(isinstance(record, dict) and canonical(record.get('manifest')) == self.frozen,
                 'followup manifest changed')
            self.port.save(dict(schemaVersion=1, kind='bollard-followup', binding=self.binding,
                                state=record['state'], noReplay=True, caseRecord=copy.deepcopy(record)))
        except BaseException:
            self.poisoned = True
            raise


def execute(parent_read, manifest, link, followup_factory, api, guard, run_id):
    """Offline injectable boundary. Ports may not retry, reset, replace or resume a held slot.

    parent_read returns (authenticated exact claim, Git blob revision). followup_factory takes
    the original SHA only and MUST use a separate fixed create-only/CAS namespace, never the
    accepted parent path. All parent reads are read-only; mismatches hold. A side-effecting
    persistence port must treat errors as uncertain, including failure to acknowledge creation.
    """
    parent, revision = parent_read()
    parent = copy.deepcopy(parent)
    link = copy.deepcopy(link)
    approved, frozen, sha = validate(parent, revision, manifest, link)
    expected_parent, expected_link = canonical(parent), canonical(link)
    need(isinstance(run_id, str) and 0 < len(run_id) <= 100, 'followup run refused')

    def check():
        need(canonical(approved) == frozen and canonical(link) == expected_link,
             'followup input changed')
        guard()
        current, current_revision = parent_read()
        need(current_revision == revision and canonical(current) == expected_parent,
             'parent changed; hold followup')
        need(canonical(approved) == frozen and canonical(link) == expected_link,
             'followup changed during guard')

    check()
    api.preflight([copy.deepcopy(approved['report'])])
    check()
    port = FollowupClaim(followup_factory(sha), sha, revision, parent, link, approved)
    state = reserve(approved, frozen, lambda identity: port, run_id)
    check()
    return perform(state, api, check)
