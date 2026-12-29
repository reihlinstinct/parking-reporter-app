"""Source-level contract only. Gradle build/device acceptance is separate."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]

def active_source(text):
    return re.sub(r"//[^\n]*", "", text)

class CompileSdkMinorContract(unittest.TestCase):
    def setUp(self):
        self.source = active_source((ROOT / "app/build.gradle.kts").read_text())

    def test_explicit_compile_sdk_minor(self):
        self.assertEqual(1, len(re.findall(r"\bcompileSdk\s*\{", self.source)))
        self.assertNotRegex(self.source, r"\bcompileSdk\s*=")
        self.assertRegex(self.source, r"compileSdk\s*\{\s*version\s*=\s*release\(37\)\s*\{\s*minorApiLevel\s*=\s*1\s*\}\s*\}")

    def test_runtime_bounds_unchanged(self):
        self.assertEqual(["26"], re.findall(r"\bminSdk\s*=\s*(\d+)", self.source))
        self.assertEqual(["37"], re.findall(r"\btargetSdk\s*=\s*(\d+)", self.source))

    def test_same_bom_for_production_and_instrumentation(self):
        for configuration in ("implementation", "androidTestImplementation"):
            self.assertIn(configuration + '(platform("androidx.compose:compose-bom:2026.11.01"))', self.source)

if __name__ == "__main__":
    unittest.main()
