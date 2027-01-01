"""Each encrypted envelope names itself when it is the one that failed.

Found by Pally reviewing #1249: both layouts are sealed in one loop and the refusal
read "encrypted package missing" for either, so a failed batch envelope sent the
reader to the flat package, which was present. These pin the wording per envelope.
"""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import package_approved_report as lane
from live_batch_input import InvalidBatch


class EnvelopeRefusalTest(unittest.TestCase):
    def seal(self, name, missing_message, sealed_exists):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            plain = base / 'approved-report.zip'
            plain.write_bytes(b'synthetic-plain')
            sealed = base / name
            if sealed_exists:
                sealed.write_bytes(b'synthetic-ciphertext')
            with mock.patch.object(lane.subprocess, 'run') as run:
                lane.seal_envelope(plain, sealed, {}, missing_message)
            self.assertEqual(run.call_count, 1)

    def test_batch_envelope_names_the_batch(self):
        with self.assertRaises(InvalidBatch) as caught:
            self.seal('approved-report-batch.zip.enc', 'encrypted batch package missing', False)
        self.assertEqual(str(caught.exception), 'encrypted batch package missing')

    def test_flat_envelope_keeps_its_original_wording(self):
        with self.assertRaises(InvalidBatch) as caught:
            self.seal('approved-report-package.zip.enc', 'encrypted package missing', False)
        self.assertEqual(str(caught.exception), 'encrypted package missing')

    def test_a_sealed_envelope_passes(self):
        self.seal('approved-report-batch.zip.enc', 'encrypted batch package missing', True)

    def test_encryption_failure_names_the_envelope(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            plain = base / 'approved-report.zip'
            plain.write_bytes(b'synthetic-plain')
            with mock.patch.object(lane.subprocess, 'run', side_effect=OSError('no openssl')):
                with self.assertRaises(InvalidBatch) as caught:
                    lane.seal_envelope(plain, base / 'approved-report-batch.zip.enc', {},
                                       'encrypted batch package missing')
        self.assertEqual(str(caught.exception), 'package encryption failed: batch package missing')


if __name__ == '__main__':
    unittest.main()
