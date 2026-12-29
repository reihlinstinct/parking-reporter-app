"""Exercise build downloads in temporary workspaces without network access."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ASSETS = {
    "wrapper": ("gradle/wrapper/gradle-wrapper.jar", "621008afc4f5d59357fcf06ffa644dd5aade5e091bdc363742710445f73cdaf8"),
    "ocr_model": ("app/src/main/assets/tessdata/eng.traineddata", "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2"),
}
BAD = b"invalid fixture"


class PrepareBuildDownloadsTest(unittest.TestCase):
    def run_prepare(self, name, work, curl_status=0):
        bindir = work / "bin"
        bindir.mkdir()
        curl = bindir / "curl"
        curl.write_text(
            '#!/bin/sh\nprintf "%s\\n" "$@" > "$CALL_LOG"\n'
            'while [ "$1" != "-o" ]; do shift; done\n'
            'printf "invalid fixture" > "$2"\nexit "$FAKE_EXIT"\n',
            encoding="utf-8",
        )
        curl.chmod(0o755)
        return subprocess.run(
            ["sh", str(ROOT / "scripts" / f"prepare_{name}.sh")], cwd=work, text=True,
            capture_output=True, timeout=10,
            env={**os.environ, "PATH": f"{bindir}:{os.environ['PATH']}",
                 "CALL_LOG": str(work / "called"), "FAKE_EXIT": str(curl_status)},
        )

    def test_bad_existing_and_downloaded_assets_are_removed(self):
        for name, (relative, expected) in ASSETS.items():
            for existing in (True, False):
                with self.subTest(asset=name, existing=existing), tempfile.TemporaryDirectory() as temp:
                    work = Path(temp)
                    asset = work / relative
                    if existing:
                        asset.parent.mkdir(parents=True)
                        asset.write_bytes(BAD)
                    result = self.run_prepare(name, work)
                    self.assertEqual(result.returncode, 1, result)
                    self.assertFalse(asset.exists())
                    self.assertIn(expected, result.stderr)
                    self.assertIn(hashlib.sha256(BAD).hexdigest(), result.stderr)
                    self.assertEqual((work / "called").exists(), not existing)

    def test_failed_transfers_leave_no_partial_file_and_room_to_retry(self):
        for name, (relative, _) in ASSETS.items():
            with self.subTest(asset=name), tempfile.TemporaryDirectory() as temp:
                work = Path(temp)
                result = self.run_prepare(name, work, curl_status=22)
                self.assertEqual(result.returncode, 1, result)
                self.assertFalse((work / relative).exists())
                self.assertIn("could not download", result.stderr)
                args = (work / "called").read_text(encoding="utf-8").splitlines()
                self.assertEqual(args[args.index("--max-time") + 1], "45")
                self.assertEqual(args[args.index("--retry-max-time") + 1], "180")

    def test_verified_wrapper_is_reused_and_reaches_ocr_preparation(self):
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            wrapper = work / ASSETS["wrapper"][0]
            wrapper.parent.mkdir(parents=True)
            shutil.copyfile(ROOT / ASSETS["wrapper"][0], wrapper)
            (work / "scripts").mkdir()
            (work / "scripts" / "prepare_ocr_model.sh").write_text("touch ocr-called\n", encoding="utf-8")
            result = self.run_prepare("wrapper", work)
            self.assertEqual(result.returncode, 0, result)
            self.assertTrue((work / "ocr-called").exists())
            self.assertFalse((work / "called").exists())


if __name__ == "__main__":
    unittest.main()
