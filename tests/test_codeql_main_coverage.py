from pathlib import Path
import unittest
class CodeqlCoverageTest(unittest.TestCase):
    def test_every_main_push_has_all_three_languages_and_manual_compile(self):
        text = (Path(__file__).resolve().parents[1] / '.github/workflows/codeql.yml').read_text()
        for value in ['push:\n    branches: [main]', 'schedule:', 'workflow_dispatch:',
                      "if: github.ref == 'refs/heads/main'", 'runs-on: ubuntu-24.04',
                      'language: java-kotlin', 'language: python', 'language: actions',
                      ':app:compileDebugKotlin :app:compileDebugJavaWithJavac', 'security-events: write']:
            self.assertIn(value, text)
        self.assertNotIn('permissions: read-all', text)
        self.assertNotIn('paths:', text)
