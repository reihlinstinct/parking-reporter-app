"""Pure exact correlation of a narrow archived case shape to an authenticated claim.

Not a whole-history permission. Unrecognized files and extra conflicting fields remain
held by the caller; a folder name or receipt status alone never establishes equivalence.
"""
from approved_report import normalize, canonical
from supervised_api_trial import attachable_receipt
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


def correlate_accepted_archive(report, receipt, authenticated_record, original_sha):
    """Bind the accepted-claim archive shape without trusting numeric email metadata."""
    need(canonical(receipt)==canonical(authenticated_record),'archive receipt differs from authenticated claim')
    manifest,_=normalize(authenticated_record['manifest']);r=manifest['report']
    originals=manifest['originals'];photos=r['photos'];case=authenticated_record.get('case',{})
    allowed={'schema_version','id','status','photo','plate','captured_at','received_at',
        'location_source','address','approved_description','subject_code','photo_sha256',
        'outgoing_sha256','registry','web_case_id','municipal_case_id','municipal_reference',
        'numeric_reference_association','municipalCreateAccepted','photosAttached','run_url',
        'source_commit','source_message_id','noReplay','numeric_receipt_email_id',
        'numeric_receipt_body','municipal_status','numeric_receipt_candidates',
        'numeric_previous_mapping_superseded'}
    nested=isinstance(report,dict) and report.get('status')=='filed_photos_attached'
    address=dict(street=r['streetName'],house_number=r['houseNumber'])
    if nested:
        allowed |= {'photos','originals','numeric_receipt_message_id','numeric_receipt_city_time'}
        address['location_description']=r['locationDescription']
        need(report.get('photos')==photos and report.get('originals')==originals and
             report.get('photo')==originals[0]['path'] and
             all(k not in report or (isinstance(report[k],str) and 0<len(report[k])<=1000)
                 for k in ('numeric_receipt_message_id','numeric_receipt_city_time')),
             'accepted nested archive evidence binding differs')
    need(isinstance(report,dict) and set(report)<=allowed and
         type(report.get('schema_version')) is int and report['schema_version']==1 and
         isinstance(report.get('id'),str) and bool(report['id']) and
         ((len(originals)==1 and len(photos)==1) or
          (nested and len(originals)>1 and len(originals)==len(photos) and not r.get('plate'))) and
         any(o['sha256']==original_sha for o in originals) and
         report.get('photo_sha256')==originals[0]['sha256'] and
         report.get('outgoing_sha256')==photos[0]['sha256'] and
         report.get('plate')==r.get('plate') and report.get('subject_code')==r['subjectCode'] and
         report.get('approved_description')==r['text'] and
         report.get('address')==address,
         'accepted archive report binding differs')
    need(report.get('status')==('filed_photos_attached' if nested else 'filed_photo_attached') and report.get('noReplay') is True and
         report.get('municipalCreateAccepted') is True and report.get('photosAttached') is True and
         authenticated_record.get('schemaVersion')==1 and authenticated_record.get('noReplay') is True and
         authenticated_record.get('state')=='complete' and authenticated_record.get('municipalCreateAccepted') is True and
         authenticated_record.get('photosAttached') is True and
         authenticated_record.get('photos')==[dict(sha256=p['sha256'],state='attached') for p in photos] and
         attachable_receipt(case) and bool(case.get('WebCaseIdInCRM')) and
         report.get('web_case_id')==case['WebCaseIdInCRM'] and
         report.get('municipal_case_id')==case.get('CaseIdInCRM') and
         isinstance(authenticated_record.get('runId'),str) and bool(authenticated_record['runId']) and
         report.get('run_url')=='https://github.com/reihlinstinct/parking-reporter-app/actions/runs/'+authenticated_record['runId'],
         'accepted archive effect binding differs')
    return dict(originalSha256=original_sha,reportId=r['reportId'],webCase=case['WebCaseIdInCRM'])
