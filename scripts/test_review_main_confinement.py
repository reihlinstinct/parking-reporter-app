"""Source guard for #646. Native matrix remains the execution proof."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / 'app/src/main/java/io/github/reihlinstinct/reporter/ui'


def body(source, marker):
    start = (source.index('\n', source.index(marker)) - 1 if 'produceState' in marker else source.index('{', source.index(marker)))
    depth = 1
    end = start + 1
    while depth:
        depth += (source[end] == '{') - (source[end] == '}')
        end += 1
    return source[start + 1:end - 1].strip()


class ReviewMainConfinement(unittest.TestCase):
    def test_primary_and_extra_preview_producers_pin_before_io(self):
        source = (UI / 'AppShell.kt').read_text()
        for marker in ('val preview by produceState', 'val extraPreviews by produceState'):
            with self.subTest(marker=marker):
                block = body(source, marker)
                self.assertTrue(block.startswith('val producer = this\n                withContext(Dispatchers.Main) {'))
                self.assertIn('producer.value = withContext(Dispatchers.IO)', block)

    def test_reload_and_history_pin_before_io(self):
        source = (UI / 'AppShell.kt').read_text()
        self.assertIn('suspend fun reload() = withContext(Dispatchers.Main)', source)
        self.assertTrue(body(source, 'LaunchedEffect(records)').startswith('withContext(Dispatchers.Main) {'))

    def test_address_loader_never_publishes_directory_from_io(self):
        source = (UI / 'AppShell.kt').read_text()
        block = body(source, 'val loaded = withContext(Dispatchers.IO)')
        self.assertIn('streetDirectoryLoader.invoke()', block)
        self.assertNotIn('streetsDirectory =', block)
        self.assertIn('loaded.getOrNull()?.let { streetsDirectory = it }', source)

    def test_review_score_and_address_pin_outer_coroutine(self):
        source = (UI / 'ReviewScreen.kt').read_text()
        self.assertTrue(body(source, 'LaunchedEffect(initial.evidence.stableId, image)').startswith('withContext(Dispatchers.Main) {'))
        self.assertIn('suspend fun findAddress() = withContext(Dispatchers.Main)', source)


if __name__ == '__main__':
    unittest.main()
