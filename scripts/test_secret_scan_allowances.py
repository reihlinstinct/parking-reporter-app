"""Real pinned gitleaks regression, synthetic-only fixtures and negative controls."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BIN = os.environ.get('GITLEAKS_BIN')


@unittest.skipUnless(BIN, 'Set GITLEAKS_BIN to the verified 8.30.1 binary')
class ScannerAllowanceTest(unittest.TestCase):
    def test_narrow_allowances_do_not_suppress_other_values_paths_or_rules(self):
        self.assertEqual('8.30.1', subprocess.check_output([BIN, 'version'], text=True).strip())
        current = 'app/src/test/java/io/github/reihlinstinct/reporter/'
        legacy = 'app/src/test/java/il/sidewalks/reporter/'
        fixture = 'val key = "' + 'synthetic-' + 'api-key-7f3a' + '"\n'
        comment = '// Positional schema has no keys or extension map: ' + 'duplicate/unknown fields can only be extra bytes.\n'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def put(path, text):
                p = root / path
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(text)
            for prefix in (current, legacy):
                put(prefix+'registry/VehicleRegistryClientTest.kt', fixture)
            put(current+'security/ReviewRecoveryCodecTest.kt', comment)
            report = root/'findings.json'
            def scan():
                result = subprocess.run([BIN, 'dir', '.', '--config', str(ROOT/'.gitleaks.toml'),
                    '--redact', '--report-format', 'json', '--report-path', str(report)],
                    cwd=root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return result.returncode, json.loads(report.read_text())
            code, findings = scan()
            self.assertEqual(0, code)
            self.assertEqual([], findings)
            # Same generic rule, different value in allowed path must be detected.
            put(current+'registry/VehicleRegistryClientTest.kt', 'api_key = "' + 'syntheticOTHER' + 'key01234567890123456789' + '"\n')
            # Same known synthetic value outside the two exact paths must be detected.
            put('outside.kt', fixture)
            # A different credential rule in the allowed file must still be detected.
            token = 'gh'+'p_'+'Ab3Cd4Ef5Gh6Ij7Kl8Mn9Op0Qr1St2Uv3Wx4'
            put(current+'security/ReviewRecoveryCodecTest.kt', comment+'token = "'+token+'"\n')
            code, findings = scan()
            self.assertNotEqual(0, code)
            pairs = {(f['File'], f['RuleID']) for f in findings}
            self.assertIn((current+'registry/VehicleRegistryClientTest.kt','generic-api-key'), pairs)
            self.assertIn(('outside.kt','generic-api-key'), pairs)
            self.assertTrue(any(path == current+'security/ReviewRecoveryCodecTest.kt' and rule != 'generic-api-key'
                                for path, rule in pairs))


if __name__ == '__main__':
    unittest.main()
