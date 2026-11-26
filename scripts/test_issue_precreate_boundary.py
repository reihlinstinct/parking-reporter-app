"""Synthetic proof of the creating/pre-create guard boundary. No network or real IDs."""
import copy
import unittest

from approved_report import perform


class PrecreateBoundaryTest(unittest.TestCase):
    def execute(self, fail_guard=None, fail_save=None, uncertain_create=False):
        self.durable = None
        self.events = []
        self.guards = 0
        self.saves = 0
        record = dict(state='reserved', photos=[dict(state='pending')])
        def save():
            self.saves += 1
            if self.saves == fail_save:
                raise ValueError('persistence failure')
            self.durable = copy.deepcopy(record)
            self.events.append(('save', record['state']))
        def guard():
            self.guards += 1
            self.events.append(('guard', self.guards))
            if self.guards == fail_guard:
                raise ValueError('history metadata refused')
        outer = self
        class Api:
            def create(self, report):
                outer.events.append(('create', None))
                if uncertain_create:
                    raise TimeoutError('unknown municipal effect')
                return dict(CaseIdInCRM='synthetic-case', WebCaseIdInCRM='synthetic-web')
            def attach(self, *args):
                outer.events.append(('attach', None))
                return True
        state = dict(manifest={}, report=dict(photos=[dict(sha256='a'*64)]),
                     originals=[], claims=[], record=record, save=save)
        return perform(state, Api(), guard)

    def test_creating_and_history_refusal_before_create(self):
        with self.assertRaisesRegex(ValueError, 'history metadata refused'):
            self.execute(fail_guard=1)
        self.assertEqual('creating', self.durable['state'])
        self.assertNotIn(('create', None), self.events)

    def test_later_history_refusal_has_attaching_state(self):
        with self.assertRaisesRegex(ValueError, 'history metadata refused'):
            self.execute(fail_guard=2)
        self.assertEqual('attaching', self.durable['state'])
        self.assertIn(('create', None), self.events)
        self.assertNotIn(('attach', None), self.events)

    def test_created_save_failure_cannot_reach_later_guard(self):
        with self.assertRaisesRegex(ValueError, 'persistence failure'):
            self.execute(fail_save=2)
        self.assertEqual('creating', self.durable['state'])
        self.assertEqual(1, self.guards)
        self.assertIn(('create', None), self.events)

    def test_attaching_save_failure_cannot_reach_later_guard(self):
        with self.assertRaisesRegex(ValueError, 'persistence failure'):
            self.execute(fail_save=3)
        self.assertEqual('created', self.durable['state'])
        self.assertEqual(1, self.guards)

    def test_uncertain_create_keeps_creating_but_not_history_refusal(self):
        with self.assertRaises(TimeoutError):
            self.execute(uncertain_create=True)
        self.assertEqual('creating', self.durable['state'])
        self.assertEqual(1, self.guards)

    def test_complete(self):
        self.assertEqual('complete', self.execute()['state'])
        self.assertEqual('complete', self.durable['state'])


if __name__ == '__main__':
    unittest.main()
