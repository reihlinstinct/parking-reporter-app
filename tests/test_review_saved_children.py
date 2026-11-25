import copy
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('gate', Path(__file__).resolve().parents[1] / 'scripts/ci/review_gate.py')
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


def child(number=902):
    ref, sha = gate.SAVED_CHILDREN[number]
    return dict(state='open', user=dict(login='reihlinstinct'),
        base=dict(ref=gate.SAVED_BASE, sha=gate.SAVED_BASE_SHA, repo=dict(full_name=gate.REPOSITORY)),
        head=dict(ref=ref, sha=sha, repo=dict(full_name=gate.REPOSITORY)))


class SavedChildReviewTest(unittest.TestCase):
    def test_only_exact_known_pairs_and_same_repository(self):
        for n in gate.SAVED_CHILDREN:
            self.assertTrue(gate.eligible(child(n), n))
        for path, value in [(('state',), 'closed'), (('base','ref'), 'other'),
            (('base','sha'), '0'*40), (('head','ref'), 'other'), (('head','sha'), '0'*40),
            (('head','repo','full_name'), 'attacker/fork'), (('base','repo','full_name'), 'attacker/fork')]:
            with self.subTest(path=path):
                pr=child();target=pr
                for key in path[:-1]:target=target[key]
                target[path[-1]]=value
                self.assertFalse(gate.eligible(pr,902))
        self.assertFalse(gate.eligible(child(),901))
        self.assertFalse(gate.eligible(child(),999))

    def test_real_review_required_and_self_review_never_accepted(self):
        sha=child()['head']['sha']
        self.assertFalse(gate.evaluate(sha, [], 'reihlinstinct')[0])
        review=dict(id=1,user=dict(login='reihl-pally',type='User'),commit_id=sha,state='APPROVED',body='Verdict: PASS')
        self.assertTrue(gate.evaluate(sha,[review],'reihlinstinct')[0])
        self.assertFalse(gate.evaluate(sha,[review],'reihl-pally')[0])
        self.assertFalse(gate.evaluate('0'*40,[review],'reihlinstinct')[0])

    def test_retarget_or_repository_change_during_review_refuses(self):
        class Client:
            def __init__(self, mutation=None):self.reads=0;self.statuses=[];self.mutation=mutation
            def api(self,path):
                self.reads+=1;pr=child()
                if self.reads>1 and self.mutation:self.mutation(pr)
                return pr
            def pages(self,path):
                return [dict(id=1,user=dict(login='reihl-pally',type='User'),commit_id=child()['head']['sha'],state='APPROVED',body='Verdict: PASS')]
            def status(self,sha,state,reason):self.statuses.append(state)
        c=Client();gate.update(c,902);self.assertEqual(c.statuses[-1],'success')
        for mutation in [lambda p:p['base'].update(ref='other'),lambda p:p['head']['repo'].update(full_name='attacker/fork'),lambda p:p['head'].update(sha='0'*40)]:
            c=Client(mutation);gate.update(c,902);self.assertEqual(c.statuses[-1],'failure')


if __name__=='__main__':unittest.main()
