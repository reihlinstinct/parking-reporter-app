from pathlib import Path
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]


class CodeqlCoverageTest(unittest.TestCase):
    def setUp(self):
        self.workflow = yaml.safe_load((ROOT / '.github/workflows/codeql.yml').read_text())

    def test_events_have_unfiltered_main_push_and_manual_weekly_routes(self):
        events = self.workflow.get('on', self.workflow.get(True))
        self.assertEqual({'push', 'schedule', 'workflow_dispatch'}, set(events))
        self.assertEqual({'branches': ['main']}, events['push'])
        self.assertEqual([{'cron': '17 3 * * 0'}], events['schedule'])
        self.assertIsNone(events['workflow_dispatch'])

    def test_concurrency_keeps_active_analysis_and_permissions_narrow(self):
        self.assertEqual({'contents': 'read'}, self.workflow['permissions'])
        self.assertEqual({
            'group': 'codeql-${{ github.workflow }}-${{ github.ref }}-${{ github.sha }}',
            'cancel-in-progress': False,
        }, self.workflow['concurrency'])
        self.assertEqual({'analyze'}, set(self.workflow['jobs']))
        job = self.workflow['jobs']['analyze']
        self.assertEqual("github.ref == 'refs/heads/main'", job['if'])
        self.assertEqual('ubuntu-24.04', job['runs-on'])
        self.assertEqual(45, job['timeout-minutes'])
        self.assertEqual({'contents': 'read', 'security-events': 'write'}, job['permissions'])
        self.assertNotIn('continue-on-error', job)

    def test_three_languages_include_real_kotlin_compile_before_analysis(self):
        job = self.workflow['jobs']['analyze']
        self.assertFalse(job['strategy']['fail-fast'])
        self.assertEqual([
            {'language': 'java-kotlin', 'build-mode': 'manual'},
            {'language': 'python', 'build-mode': 'none'},
            {'language': 'actions', 'build-mode': 'none'},
        ], job['strategy']['matrix']['include'])
        steps = job['steps']
        compile_index = next(i for i, step in enumerate(steps) if step.get('name') == 'Compile for CodeQL')
        compile_step = steps[compile_index]
        self.assertEqual("matrix.language == 'java-kotlin'", compile_step['if'])
        self.assertEqual('sh gradlew --no-daemon :app:compileDebugKotlin :app:compileDebugJavaWithJavac', compile_step['run'])
        init_index = next(i for i, step in enumerate(steps) if step.get('uses', '').startswith('github/codeql-action/init@'))
        analyze_index = next(i for i, step in enumerate(steps) if step.get('uses', '').startswith('github/codeql-action/analyze@'))
        self.assertLess(init_index, compile_index)
        self.assertLess(compile_index, analyze_index)
        self.assertEqual(False, steps[0]['with']['persist-credentials'])
        self.assertFalse(any(step.get('continue-on-error') for step in steps))


if __name__ == '__main__':
    unittest.main()
