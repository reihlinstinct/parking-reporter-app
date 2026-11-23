"""Synthetic evidence admission checks. No network or real credential values."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('guard', ROOT / 'scripts/guard_evidence_credentials.py')
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


class EvidenceCredentialTest(unittest.TestCase):
    def test_ordinary_evidence_allowed_and_vpn_files_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'result.json.enc').write_bytes(b'synthetic-ciphertext')
            guard.validate(root, {})
            for name in guard.FORBIDDEN_NAMES:
                with self.subTest(name=name):
                    path = root / name
                    path.write_bytes(b'synthetic')
                    with self.assertRaises(ValueError):
                        guard.validate(root, {})
                    path.unlink()

    def test_synthetic_github_token_and_active_secret_refused_across_chunk_boundary(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / 'response-private.jsonl'
            token = b'github' + b'_pat_' + b'SYNTHETIC_ONLY_' + b'x' * 68
            path.write_bytes(b' ' * 65530 + token)
            with self.assertRaises(ValueError):
                guard.validate(root, {})
            secret = 'synthetic-current-vpn-pass'
            path.write_bytes(b' ' * 65530 + secret.encode())
            with self.assertRaises(ValueError):
                guard.validate(root, {'VPN_L2TP_PASSWORD': secret})

    def test_symlink_and_runtime_directory_never_followed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'link').symlink_to('/run/parking-l2tp')
            with self.assertRaises(ValueError):
                guard.validate(root, {})


if __name__ == '__main__':
    unittest.main()
