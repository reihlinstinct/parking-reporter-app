import contextlib
import io
import json
import unittest

from approved_batch_worker import bounded_history_tree
from private_tree_read import read_complete_tree


class TreeReadTest(unittest.TestCase):
    def run_read(self, values):
        self.calls = 0
        def fetch():
            self.calls += 1
            value = values[min(self.calls - 1, len(values) - 1)]
            if isinstance(value, BaseException):
                raise value
            return value
        with contextlib.redirect_stdout(io.StringIO()):
            return read_complete_tree(fetch, bounded_history_tree)

    def test_valid_once(self):
        tree = {'truncated': False, 'tree': [{'path': 'synthetic'}]}
        self.assertEqual(tree, self.run_read([json.dumps(tree).encode()]))
        self.assertEqual(1, self.calls)

    def test_malformed_then_valid(self):
        good = b'{"truncated":false,"tree":[{"path":"synthetic"}]}'
        self.assertEqual(False, self.run_read([b'not JSON', good])['truncated'])
        self.assertEqual(2, self.calls)

    def test_two_malformed_stop(self):
        with self.assertRaises(ValueError):
            self.run_read([b'not JSON'])
        self.assertEqual(2, self.calls)

    def test_valid_but_refused_not_retried(self):
        for raw in [b'{}', b'[]', b'{"truncated":true,"tree":[]}',
                    b'{"truncated":false,"tree":[]}', b'x' * (8*1024*1024+1)]:
            with self.subTest(raw=raw[:40]):
                with self.assertRaises(ValueError):
                    self.run_read([raw])
                self.assertEqual(1, self.calls)

    def test_network_failure_not_retried(self):
        with self.assertRaises(TimeoutError):
            self.run_read([TimeoutError()])
        self.assertEqual(1, self.calls)

    def test_type_not_retried(self):
        with self.assertRaises(ValueError):
            self.run_read(['not bytes'])
        self.assertEqual(1, self.calls)


if __name__ == '__main__':
    unittest.main()
