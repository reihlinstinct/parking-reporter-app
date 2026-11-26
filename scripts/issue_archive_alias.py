"""Pure exact correlation of a narrow archived case shape to an authenticated claim.

Not a whole-history permission. Unrecognized files and extra conflicting fields remain
held by the caller; a folder name or receipt status alone never establishes equivalence.
"""
from approved_report import normalize, canonical
from live_batch_input import need


def correlate(report, receipt, authenticated_record, original_sha):
    need(canonical(receipt)==canonical(authenticated_record),'archive receipt differs from authenticated claim')
    manifest,_=normalize(authenticated_record['manifest']);r=manifest['report']
    need(any(x['sha256']==original_sha for x in manifest['originals']), 'archive original not claimed')
    need(isinstance(report,dict) and report.get('original_sha256')==original_sha and
         report.get('plate')==r.get('plate') and
         str(report.get('municipal_subject',{}).get('code'))==r['subjectCode'] and
         report.get('approved_description')==r['text'], 'archive report binding differs')
    submission=report.get('submission',{})
    need(submission.get('case')==authenticated_record.get('case') and
         submission.get('photo_attached')==authenticated_record.get('photosAttached') and
         report.get('status')=='submitted' and submission.get('status')=='accepted_photo_attached' and
         authenticated_record.get('state')=='complete', 'archive effect binding differs')
    return dict(originalSha256=original_sha,reportId=r['reportId'],
                webCase=authenticated_record.get('case',{}).get('WebCaseIdInCRM'))
