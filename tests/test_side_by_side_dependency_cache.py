"""Preview must use the same read-only dependency cache as green Android CI.

The two blocks are compared literally, so a change to the cache in one lane
cannot leave the other restoring a different key space. Preview builds ran on
the retired v1 exact-hash key for a while after Android CI moved to the
identity-keyed v2 cache (#1197), which meant preview stopped sharing the cache
at all: this test was red on main and nothing ran it. It is wired into
repository-checks.yml now.
"""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / '.github/workflows'
START = '      - name: Restore exact or compatible trusted dependency-only cache'
END = '      - run: sh scripts/prepare_wrapper.sh'


def workflow(name):
    return (WORKFLOWS / name).read_text()


def cache_block(name):
    text = workflow(name)
    start = text.index(START)
    end = text.index(END, start)
    return text[start:end]


class PreviewDependencyCacheTest(unittest.TestCase):
    def test_preview_restores_the_same_dependency_cache_as_android(self):
        cache = cache_block('side-by-side-preview.yml')
        self.assertEqual(cache, cache_block('android.yml'))
        # Read-only: restore only, never a save of its own.
        self.assertIn('actions/cache/restore@', cache)
        self.assertNotIn('actions/cache/save@', cache)
        # Keyed by the trusted dependency identity, not by a raw file hash or a ref.
        self.assertIn('steps.dependency-identity.outputs.exact', cache)
        self.assertIn('steps.dependency-identity.outputs.compatibility', cache)

    def test_preview_computes_the_identity_it_restores_by(self):
        # The key expressions above are empty strings if the job never runs the
        # identity step, which would silently key every preview on the same
        # prefix and restore any compatible cache at all.
        text = workflow('side-by-side-preview.yml')
        identity = text.index('      - name: Compute dependency-only cache identity')
        self.assertLess(identity, text.index(START))
        self.assertIn('python3 scripts/dependency_cache_identity.py',
                      text[identity:text.index(START)])

    def test_the_preview_cache_step_is_actually_run_by_a_workflow(self):
        # A test nobody runs protects nothing (the reason this one was red on main).
        checks = workflow('repository-checks.yml')
        self.assertIn('test_side_by_side_dependency_cache.py', checks)


if __name__ == '__main__':
    unittest.main()
