"""Discovery must import the focused Kotlin runner without parsing args or compiling."""
import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import patch


class NativeIntentRunnerImportTest(unittest.TestCase):
    def test_import_with_discovery_arguments_has_no_side_effects(self):
        path = Path(__file__).with_name('test_native_intent_contract.py')
        spec = importlib.util.spec_from_file_location('native_intent_runner_import_probe', path)
        module = importlib.util.module_from_spec(spec)
        with patch.object(sys, 'argv', ['unittest', 'discover', '-s', 'scripts']), \
             patch('subprocess.run', side_effect=AssertionError('import launched compiler')):
            spec.loader.exec_module(module)
        self.assertTrue(callable(module.main))


if __name__ == '__main__':
    unittest.main()
