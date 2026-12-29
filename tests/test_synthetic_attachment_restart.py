"""Test the host-side restart sequence without a device or any network."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts/check-synthetic-attachment-restart.sh"
FAKE_ADB = r'''#!/bin/sh
set -eu
cd "$FAKE_APP_HOME"
case "$*" in
    get-serialno) printf '%s\n' "$FAKE_SERIAL" ;;
    'shell run-as il.sidewalks.reporter mkdir -p no_backup')
        printf 'mkdir\n' >> events
        test "$FAKE_FAIL_MKDIR" = 0
        mkdir -p no_backup ;;
    "shell run-as il.sidewalks.reporter sh -c 'cat > no_backup/synthetic-attachment-restart-mode'")
        cat > no_backup/synthetic-attachment-restart-mode ;;
    'shell am instrument -w -r -e class io.github.reihlinstinct.reporter.ReviewedAttachmentKeystoreTest il.sidewalks.reporter.test/androidx.test.runner.AndroidJUnitRunner')
        cat no_backup/synthetic-attachment-restart-mode >> events
        printf '\n' >> events
        printf 'OK (1 test)\n' ;;
    'shell am force-stop il.sidewalks.reporter') printf 'force-stop\n' >> events ;;
    'shell run-as il.sidewalks.reporter rm -f no_backup/synthetic-attachment-restart-mode')
        rm -f no_backup/synthetic-attachment-restart-mode ;;
    *) exit 99 ;;
esac
'''


class SyntheticAttachmentRestartTest(unittest.TestCase):
    def run_script(self, serial="emulator-5554", fail_mkdir=False):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            app = root / "app"
            app.mkdir()
            adb = root / "adb"
            adb.write_text(FAKE_ADB, encoding="utf-8")
            adb.chmod(0o700)
            result = subprocess.run(
                ["sh", str(SCRIPT)],
                env={**os.environ, "ADB": str(adb), "FAKE_APP_HOME": str(app),
                     "FAKE_SERIAL": serial, "FAKE_FAIL_MKDIR": str(int(fail_mkdir))},
                capture_output=True, text=True, timeout=5,
            )
            marker = app / "no_backup/synthetic-attachment-restart-mode"
            self.assertFalse(marker.exists())
            events = app / "events"
            return result, events.read_text(encoding="utf-8").splitlines() if events.exists() else []

    def test_fresh_install_creates_marker_directory_before_each_phase(self):
        result, events = self.run_script()
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(["mkdir", "prepare", "force-stop", "restore"], events)
        self.assertEqual(2, result.stdout.count("OK (1 test)"))

    def test_mkdir_failure_stops_before_instrumentation(self):
        result, events = self.run_script(fail_mkdir=True)
        self.assertNotEqual(0, result.returncode)
        self.assertEqual(["mkdir"], events)

    def test_non_emulator_rejected_before_writing(self):
        result, events = self.run_script(serial="physical-device")
        self.assertNotEqual(0, result.returncode)
        self.assertEqual([], events)


if __name__ == "__main__":
    unittest.main()
