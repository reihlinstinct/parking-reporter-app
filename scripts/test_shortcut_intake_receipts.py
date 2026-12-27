from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from approved_batch_history import decrypt_claim
from approved_batch_worker import run_general_preserving_receipts
from shortcut_photo_intake import Fix, prepare
from test_approved_report_batch import Ports, case


class ReceiptTests(unittest.TestCase):
    def run_cases(self, count, numbers, **knobs):
        manifests = [case(i + 1, '1280', 1)[0] for i in range(count)]
        ports = Ports(**knobs)
        create = ports.create

        def with_number(report):
            return dict(create(report), CaseNumberInCRM=numbers[ports.creates - 1])

        ports.create = with_number
        password = b'synthetic-test-password'
        with TemporaryDirectory() as root:
            args = root, manifests, ports, ports.claim, ports.reconcile, ports.guard, 'synthetic', password
            if knobs:
                with self.assertRaisesRegex(ValueError, 'uncertain'):
                    run_general_preserving_receipts(*args)
            else:
                run_general_preserving_receipts(*args)
            path = Path(root) / 'case-list.json.enc'
            content = path.read_bytes()
            self.assertNotIn(b'2099-0123456', content)
            value = json.loads(decrypt_claim(content, password))
            self.assertEqual({p.name for p in Path(root).iterdir()}, {'case-list.json.enc', 'result.json.enc'})
        return value['cases'], ports

    def test_single_photo_uses_same_route_and_produces_one_number(self):
        rows, ports = self.run_cases(1, ['2099-0123456'])
        self.assertEqual(rows, [dict(reportId='case1', status='filed', caseNumber='2099-0123456')])
        self.assertEqual((ports.creates, ports.attaches), (1, 1))

    def test_every_case_lists_in_order_even_when_city_did_not_return_number(self):
        rows, _ = self.run_cases(3, ['2099-0123456', None, 'synthetic-web-ref'])
        self.assertEqual([r['reportId'] for r in rows], ['case1', 'case2', 'case3'])
        self.assertEqual([r['status'] for r in rows], ['filed', 'filed', 'filed'])
        self.assertEqual([r['caseNumber'] for r in rows], ['2099-0123456', None, None])

    def test_attachment_failure_preserves_case_number_and_later_case_is_not_claimed_filed(self):
        rows, ports = self.run_cases(3, ['2099-0123456', '2099-0123457'], fail_attach_at=2)
        self.assertEqual([r['status'] for r in rows], ['filed', 'accepted_attachments_unconfirmed', 'no_confirmed_receipt'])
        self.assertEqual([r['caseNumber'] for r in rows], ['2099-0123456', '2099-0123457', None])
        self.assertEqual(ports.creates, 2)

    def test_unknown_create_has_no_number_and_does_not_resend(self):
        rows, ports = self.run_cases(2, [], fail_create_at=1)
        self.assertEqual([r['status'] for r in rows], ['no_confirmed_receipt', 'no_confirmed_receipt'])
        self.assertTrue(all(r['caseNumber'] is None for r in rows))
        self.assertEqual(ports.creates, 1)


ADDRESS = dict(CaseStreetCode='10', CaseStreetName='Synthetic', CaseHouseNumber='1',
               CoordinateX=220000, CoordinateY=630000)


class ShortcutContractTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2099, 1, 1, tzinfo=timezone.utc)
        self.events = []

    def ports(self, source='manual'):
        def choose(photo, options):
            self.assertEqual(options, ('manual', 'current_phone_gps'))
            self.events.append(('choice', photo))
            return source

        def locator():
            self.events.append(('read_phone_gps',))
            return Fix(31.77, 35.21, self.now)

        def gps(fix):
            self.events.append(('resolve_gps', fix.latitude))
            return ADDRESS.copy()

        def text(address):
            self.events.append(('resolve_text', address))
            return dict(ADDRESS, AddressMatchType='exact_text')

        def confirm(photo, address, selected):
            self.assertEqual(address['CaseHouseNumber'], '1')
            self.events.append(('confirm', photo, selected))
            return True

        return dict(choose=choose, manual_address=lambda photo: ' Synthetic 1 ', current_gps=locator,
                    resolve_gps=gps, resolve_text=text, confirm=confirm, now=lambda: self.now)

    def test_manual_is_typed_and_resolved_server_side_only_after_choice(self):
        rows = prepare([('photo1', None)], **self.ports())
        self.assertEqual(self.events, [('choice','photo1'), ('resolve_text','Synthetic 1'), ('confirm','photo1','manual')])
        self.assertEqual(rows, [dict(photoId='photo1', address=ADDRESS, locationSource='manual')])

    def test_phone_location_requires_explicit_choice_and_uses_gps_path(self):
        rows = prepare([('hasExif', Fix(31.78, 35.21)), ('noExif', None)], **self.ports('current_phone_gps'))
        self.assertEqual([r['locationSource'] for r in rows], ['photo_gps','current_phone_gps'])
        self.assertEqual(self.events, [('resolve_gps',31.78), ('confirm','hasExif','photo_gps'), ('choice','noExif'),
                                       ('read_phone_gps',), ('resolve_gps',31.77), ('confirm','noExif','current_phone_gps')])

    def test_missing_or_stale_phone_location_and_no_exact_text_match_fail_closed(self):
        args = self.ports('current_phone_gps')
        for fix in [None, Fix(31.74,35.2, self.now-timedelta(minutes=15)), Fix(31.74,35.2,self.now+timedelta(seconds=1))]:
            with self.subTest(fix=fix), self.assertRaisesRegex(ValueError, 'current location unavailable'):
                prepare([('photo', None)], **dict(args, current_gps=lambda: fix))
        manual = self.ports()
        with self.assertRaisesRegex(ValueError, 'not an exact match'):
            prepare([('photo', None)], **dict(manual, resolve_text=lambda _: dict(ADDRESS, AddressMatchType='nearest_far')))
        self.assertIsNone(prepare([('photo', None)], **dict(manual, resolve_text=lambda _: None)))
        self.assertIsNone(prepare([('photo', None)], **dict(manual, confirm=lambda *args: False)))
        self.assertFalse(any(e[0]=='read_phone_gps' for e in self.events))

    def test_one_and_many_use_same_port_and_no_fixed_selection_limit(self):
        for count in [1, 26]:
            rows = prepare([(f'p{i}', Fix(31.77,35.20)) for i in range(count)], **self.ports())
            self.assertEqual(len(rows), count)
        self.assertIsNone(prepare([('p', None)], **self.ports(None)))
        with self.assertRaisesRegex(ValueError, 'at least one photo'):
            prepare([], **self.ports())


if __name__ == '__main__':
    unittest.main()
