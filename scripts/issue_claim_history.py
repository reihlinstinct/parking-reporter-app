"""Inactive authenticated claim classifier. Not a complete archive/history adapter.

Only a complete, authenticated original-claim envelope with every slot understood can
classify evidence as old parking. It never authorizes bypassing other archive aliases.
"""
import hashlib
import json
from approved_report import normalize
from approved_batch_history import decrypt_claim
from live_batch_input import need, no_duplicates
from report_issue_identity import issue_identity


def inspect(encrypted, password, original_sha, current_identity, *, key_id, seed):
    raw = decrypt_claim(encrypted, password)
    value = json.loads(raw, object_pairs_hook=no_duplicates,
                       parse_constant=lambda _: (_ for _ in ()).throw(ValueError('invalid claim')))
    need(isinstance(value, dict) and value.get('noReplay') is True, 'historical claim unavailable')
    if value.get('schemaVersion') == 2:
        need(value.get('sharedOriginalSha256') == original_sha and
             isinstance(value.get('cases'), dict) and 2 <= len(value['cases']) <= 20,
             'historical aggregate unavailable')
        slots = list(value['cases'].items())
    else:
        need(value.get('schemaVersion') == 1 and isinstance(value.get('manifest'), dict),
             'historical claim schema unavailable')
        slots = [(value['manifest'].get('report', {}).get('reportId'), value)]
    identities=[]
    for report_id, record in slots:
        need(isinstance(record, dict) and record.get('schemaVersion') == 1 and
             record.get('noReplay') is True and
             record.get('state') in {'reserved','creating','created','attaching','complete'},
             'historical slot unavailable')
        manifest, _ = normalize(record['manifest']);report=manifest['report']
        need(report['reportId'] == report_id and
             any(x['sha256'] == original_sha for x in manifest['originals']),
             'historical original binding unavailable')
        # Missing old nonparking identity is unresolved, never declared a new issue.
        need(report['subjectCode'] in {'1144','1145'} and report.get('plateClass','regular') == 'regular',
             'historical nonparking or special identity unresolved')
        identities.append(issue_identity(original_sha,key_id=key_id,seed=seed,kind='vehicle',
            category=report['subjectCode'],real_plate=report.get('plate')))
    return dict(sourceSha256=hashlib.sha256(encrypted).hexdigest(),reused=True,
                sameIssueHeld=current_identity in identities,identities=sorted(identities))
