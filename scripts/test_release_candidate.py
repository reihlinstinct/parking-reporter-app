"""Offline tests. No GitHub network commands, releases, or live inputs."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parent
WORKFLOW = SCRIPTS.parent / '.github/workflows/release.yml'


class CandidateTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.run_cmd('git', 'init', '-q')
        self.run_cmd('git', 'config', 'user.name', 'Synthetic release test')
        self.run_cmd('git', 'config', 'user.email', 'release-test@example.invalid')
        (self.root / 'app').mkdir()
        (self.root / 'scripts').mkdir()
        (self.root / 'CHANGELOG.md').write_text('## [Unreleased]\n\n## [1.2.3]\n')
        (self.root / 'app/build.gradle.kts').write_text('versionCode = 10\nversionName = "1.2.3"\n')
        for name in ('release.py', 'package_release_candidate.sh', 'verify_release_candidate.py'):
            shutil.copyfile(SCRIPTS / name, self.root / 'scripts' / name)
        self.commit('chore: initial')
        self.run_cmd('git', 'tag', 'v1.2.3')
        self.output = self.root / '.git' / 'candidate'
        self.output.mkdir()

    def run_cmd(self, *command, env=None, check=True):
        return subprocess.run(command, cwd=self.root, env=env, check=check,
                              text=True, capture_output=True)

    def commit(self, subject):
        self.run_cmd('git', 'add', '.')
        self.run_cmd('git', '-c', 'commit.gpgsign=false', 'commit', '--allow-empty', '-qm', subject)

    def candidate(self, daily=True):
        return self.run_cmd(sys.executable, 'scripts/release.py', '--candidate-only', env={
            **os.environ, 'RELEASE_NOTES_PATH': str(self.output / 'notes.md'),
            'RELEASE_REQUIRE_FEAT_OR_FIX': '1' if daily else '', 'GITHUB_OUTPUT': '',
        }).stdout

    def package(self, check=True):
        return self.run_cmd('bash', 'scripts/package_release_candidate.sh', check=check, env={
            **os.environ, 'CANDIDATE_DIR': str(self.output), 'CANDIDATE_VERSION': '1.2.4',
        })

    def test_daily_patch_and_manifest(self):
        self.commit('fix: synthetic candidate')
        sha = self.run_cmd('git', 'rev-parse', 'HEAD').stdout.strip()
        self.assertIn('new_version=1.2.4', self.candidate())
        self.package()
        notes = (self.output / 'notes.md').read_text()
        self.assertIn('Changes in v1.2.4', notes)
        self.assertIn('שינויים בגרסה', notes)
        manifest = (self.output / 'candidate.txt').read_text()
        base = self.run_cmd('git', 'rev-parse', 'v1.2.3^{commit}').stdout.strip()
        self.assertIn(f'source_sha={sha}\nbaseline_tag=v1.2.3\nbaseline_commit={base}\nversion_tag=v1.2.4', manifest)
        self.assertEqual(self.verify().stdout.strip(), f'{sha} {base} v1.2.4')
        self.assertEqual(set(p.name for p in self.output.iterdir()), {'candidate.txt', 'notes.md', 'version.patch'})
        patch = self.output / 'version.patch'
        self.assertNotIn('notes.md', patch.read_text())
        self.run_cmd('git', 'apply', '--reverse', '--check', str(patch))
        self.assertEqual(self.run_cmd('git', 'rev-parse', 'HEAD').stdout.strip(), sha)
        self.assertEqual(self.run_cmd('git', 'tag').stdout.strip(), 'v1.2.3')

    def verify(self, check=True):
        return self.run_cmd(sys.executable, 'scripts/verify_release_candidate.py', str(self.output), check=check)

    def setup_fixed_candidate(self):
        self.commit('chore: intermediate ancestor')
        self.commit('fix: synthetic candidate')
        self.candidate()
        self.package()

    def test_retarget_of_same_tag_is_rejected(self):
        self.setup_fixed_candidate()
        self.run_cmd('git', 'tag', '-fa', 'v1.2.3', '-m', 'synthetic replacement', 'HEAD^')
        self.assertIn('Baseline tag resolves to a different commit', self.verify(check=False).stderr)

    def test_moved_head_new_version_tag_and_corrupt_notes_are_rejected(self):
        self.setup_fixed_candidate()
        self.run_cmd('git', 'reset', '--hard', 'HEAD')
        self.commit('chore: new head')
        self.assertIn('Source SHA changed', self.verify(check=False).stderr)
        self.run_cmd('git', 'reset', '--hard', 'HEAD^')
        self.run_cmd('git', 'tag', 'v1.2.4', self.run_cmd('git', 'rev-parse', 'ORIG_HEAD').stdout.strip())
        self.assertIn('Candidate version tag already exists', self.verify(check=False).stderr)
        self.run_cmd('git', 'tag', '-d', 'v1.2.4')
        (self.output / 'notes.md').write_text('altered')
        self.assertIn('Checksum mismatch for notes.md', self.verify(check=False).stderr)

    def test_unrelated_tracked_change_rejected(self):
        self.commit('fix: synthetic candidate')
        self.candidate()
        with (self.root / 'scripts/release.py').open('a') as f:
            f.write('\n# unexpected third tracked file\n')
        self.assertNotEqual(self.package(check=False).returncode, 0)
        self.assertFalse((self.output / 'version.patch').exists())

    def test_chore_does_not_qualify_daily_but_can_be_requested(self):
        self.commit('chore: synthetic candidate')
        self.assertIn('released=false', self.candidate())
        self.assertFalse((self.output / 'notes.md').exists())
        self.assertIn('new_version=1.2.4', self.candidate(daily=False))

    def test_unpublished_bump_does_not_prepare_again(self):
        self.commit('fix: synthetic candidate')
        self.candidate()
        self.commit('chore(release): v1.2.4')
        self.assertIn('released=false', self.candidate())
        self.assertEqual(self.run_cmd('git', 'status', '--porcelain').stdout, '')

    def test_missing_or_wrong_version_has_no_candidate(self):
        self.run_cmd('git', 'tag', '-d', 'v1.2.3')
        self.commit('fix: synthetic candidate')
        self.assertIn('released=false', self.candidate())
        self.assertFalse((self.output / 'notes.md').exists())
        self.run_cmd('git', 'tag', 'v1.2.3', 'HEAD^')
        self.candidate()
        gradle = self.root / 'app/build.gradle.kts'
        gradle.write_text(gradle.read_text().replace('1.2.4', '1.2.5'))
        self.assertNotEqual(self.package(check=False).returncode, 0)
        self.assertFalse((self.output / 'version.patch').exists())

    def test_workflow_trigger_and_effect_boundary(self):
        text = WORKFLOW.read_text()
        self.assertFalse(re.search(r'(?m)^  (pull_request|pull_request_target|release|create):', text.split('jobs:')[0]))
        self.assertIn('    branches: [main]', text)
        self.assertIn("github.ref == 'refs/heads/main'", text)
        for forbidden in ('RELEASE_PAT', 'contents: write', 'gh release', 'git push', 'git tag ', 'Stable', 'workflow run ', 'gh pr create'):
            self.assertNotIn(forbidden, text)
        step = re.search(r'        run: \|\n(          # Only trusted main.*?)(?=      - name:)', text, re.S)[1]
        gate = self.root / 'gate.sh'
        gate.write_text('set -euo pipefail\n' + step)
        binary = self.root / '.git' / 'bin'
        binary.mkdir()
        gh = binary / 'gh'
        gh.write_text('#!/bin/sh\n[ "$STUB_LABELS" != failure ] || exit 1\nprintf "%s\\n" "$STUB_LABELS"\n')
        gh.chmod(0o755)
        output = self.output / 'gate'
        for event, labels, ref, expected, code in (
            ('push', 'release', 'main', 'go=true\n', 0),
            ('push', 'not-release', 'main', 'go=false\n', 0),
            ('push', 'failure', 'main', '', 1),
            ('schedule', '', 'main', 'go=true\nrequire_feat_or_fix=1\n', 0),
            ('workflow_dispatch', '', 'main', 'go=true\n', 0),
            ('workflow_dispatch', 'failure', 'other', 'go=false\n', 0),
            ('pull_request', '', 'main', '', 1),
        ):
            with self.subTest(event=event, labels=labels, ref=ref):
                output.write_text('')
                result = self.run_cmd('bash', str(gate), check=False, env={
                    **os.environ, 'PATH': f'{binary}:{os.environ["PATH"]}', 'STUB_LABELS': labels,
                    'EVENT': event, 'REF': f'refs/heads/{ref}', 'GITHUB_OUTPUT': str(output),
                    'GITHUB_REPOSITORY': 'synthetic/repo', 'SHA': '0' * 40,
                })
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertEqual(output.read_text(), expected)


if __name__ == '__main__':
    unittest.main()
