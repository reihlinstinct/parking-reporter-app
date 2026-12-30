"""Real pinned gitleaks regression, synthetic-only fixtures and negative controls."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BIN = os.environ.get('GITLEAKS_BIN')

# A skip is right on a developer machine and wrong in CI: the pinned binary is
# installed by scripts/ci/install_gitleaks.sh, so a missing one there means the
# regression silently did not run.
if os.environ.get('CI') and not BIN:
    raise SystemExit('CI must set GITLEAKS_BIN to the checksum-verified 8.30.1 binary')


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
            # A different value in the LEGACY registry path must be detected: the
            # allowance is one exact value, not the path.
            put(legacy+'registry/VehicleRegistryClientTest.kt',
                'api_key = "' + 'syntheticLEGACY' + 'key01234567890123456789' + '"\n')
            # A different credential rule in the allowed file must still be detected.
            token = 'gh'+'p_'+'Ab3Cd4Ef5Gh6Ij7Kl8Mn9Op0Qr1St2Uv3Wx4'
            # The allowed codec COMMENT line with a real generic key under it must
            # be detected: the allowance is that exact line, not the file. The
            # github-pat rule keeps the second negative control from earlier.
            other = 'syntheticOTHER' + 'key01234567890123456789'
            put(current+'security/ReviewRecoveryCodecTest.kt',
                comment + 'api_key = "' + other + '"\n' + 'token = "' + token + '"\n')
            code, findings = scan()
            self.assertNotEqual(0, code)
            pairs = {(f['File'], f['RuleID']) for f in findings}
            self.assertIn((current+'registry/VehicleRegistryClientTest.kt','generic-api-key'), pairs)
            self.assertIn((legacy+'registry/VehicleRegistryClientTest.kt','generic-api-key'), pairs)
            self.assertIn(('outside.kt','generic-api-key'), pairs)
            self.assertIn((current+'security/ReviewRecoveryCodecTest.kt','generic-api-key'), pairs)
            self.assertTrue(any(path == current+'security/ReviewRecoveryCodecTest.kt' and rule != 'generic-api-key'
                                for path, rule in pairs))


if __name__ == '__main__':
    unittest.main()
