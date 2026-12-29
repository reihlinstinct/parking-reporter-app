"""Inactive pure CI input binding, not an authority or history source."""
import hashlib
import hmac
from approved_report import canonical, normalize
from live_batch_input import need
from report_issue_identity import issue_identity


def bind(manifest, *, key_id, seed, kind, stable_issue_id=None):
    """Compute identity from the normalized actual report, never admission's claimed identity.

    Key custody, the persistent issue ID and verified vehicle plate remain caller duties.
    This returns no submission or consent token and performs no effects.
    """
    approved, frozen = normalize(manifest)
    need(len(approved['originals']) == 1 or kind == 'nonvehicle', 'multi-original vehicle binding refused')
    report = approved['report']
    plate = report.get('plate')
    if kind == 'nonvehicle':
        # Preserve an absent plate in the municipal payload. An explicit empty field is
        # not needed here and must not become an accidental substitute for verification.
        need('plate' not in report and 'plateClass' not in report, 'nonvehicle plate fields refused')
    identity = issue_identity(approved['originals'][0]['sha256'], key_id=key_id, seed=seed,
        kind=kind, category=report['subjectCode'], real_plate=plate,
        issue_id=stable_issue_id, plate_class=report.get('plateClass', 'regular'))
    if len(approved['originals']) > 1:
        # Stable logical issue identity does not change if evidence is reordered or expanded.
        # The entire ordered manifest remains independently bound below.
        identity = hmac.new(seed, canonical(dict(domain='parking-report/multi-evidence-issue/v1',
            keyId=key_id, stableIssueId=stable_issue_id)).encode(), hashlib.sha256).hexdigest()
    return dict(issueIdentity=identity, kind=kind,
        manifestSha256=hashlib.sha256(frozen.encode()).hexdigest())


def verify(manifest, admission, *, key_id, seed, kind, stable_issue_id=None):
    expected = bind(manifest, key_id=key_id, seed=seed, kind=kind,
                    stable_issue_id=stable_issue_id)
    need(isinstance(admission, dict) and set(admission) <= set(expected) | {'acknowledgment'} and
         all(admission.get(k) == v for k, v in expected.items()), 'verified report binding refused')
    return expected
