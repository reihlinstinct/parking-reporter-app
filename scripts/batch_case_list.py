"""Private presentation model for the approved report batch and one-case fallback.

Never use internal references as public municipal numbers. No effect, history
mutation, or logging lives here. Calls observe only acknowledged journal states.
"""
from pathlib import Path
import re

from live_batch_input import need
from supervised_api_trial import encrypt_record


CASE_NUMBER = re.compile(r'[0-9]{4}-[0-9]{7}\Z')


class CaseList:
    def __init__(self, manifests):
        ids = [m['report']['reportId'] for m in manifests]
        # Mirror approved-report's existing ID shape. Batch admission independently
        # applies its narrower ID rule; presentation must not change either route.
        need(bool(ids) and all(isinstance(r, str) and 0 < len(r) <= 200 for r in ids) and len(ids) == len(set(ids)),
             'private case list input refused')
        self.rows = {rid: dict(reportId=rid, status='no_confirmed_receipt', caseNumber=None) for rid in ids}

    def observe(self, record):
        rid = record['manifest']['report']['reportId']
        need(rid in self.rows and record.get('municipalCreateAccepted') is True, 'private case receipt refused')
        state = record['state']
        need(state in ('created', 'complete'), 'private case receipt state refused')
        number = record['case'].get('CaseNumberInCRM')
        # The city may omit the number, or return only internal references or
        # a placeholder. Display exactly a verified number, never a guess.
        if not (isinstance(number, str) and CASE_NUMBER.fullmatch(number) and number != '0000-0000000'):
            number = None
        complete = state == 'complete' and record.get('photosAttached') is True
        self.rows[rid] = dict(reportId=rid, status='filed' if complete else 'accepted_attachments_unconfirmed',
                              caseNumber=number)

    def result(self):
        return dict(schemaVersion=1, cases=[row.copy() for row in self.rows.values()])

    def persist(self, root, password):
        path = Path(root) / 'case-list.json.enc'
        # Never stage an unencrypted list or print case numbers in Actions.
        with path.open('xb') as out:
            out.write(encrypt_record(self.result(), password))
