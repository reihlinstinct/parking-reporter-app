"""Workflow structure regression. No GitHub, credentials or municipal effects."""
from pathlib import Path
import unittest
import yaml

ROOT=Path(__file__).resolve().parents[1]
SELECTED={'approved-case-batch.yml','submission-branch.yml'}
NAME="github.repository == 'reihlinstinct/parking-reporter-app'"
ID="github.repository_id == '1411863751'"
ORG="github.repository == 'civic-form-tools/parking-reporter-app'"
ORGID="github.repository_id == '1475764912'"

class IsolationTest(unittest.TestCase):
    def test_every_unselected_job_is_original_only_including_schedules_and_always(self):
        workflows=list((ROOT/'.github/workflows').glob('*.yml'))
        self.assertEqual(len(workflows),42)
        count=0
        for p in workflows:
            if p.name in SELECTED:continue
            for name,job in yaml.safe_load(p.read_text())['jobs'].items():
                condition=job.get('if','')
                with self.subTest(workflow=p.name,job=name):
                    if condition == '${{ false }}':
                        self.assertIn(p.name, {'api-vpn-login-proof.yml','live-batch-hybrid.yml'})
                        count+=1
                        continue
                    self.assertIn(NAME,condition);self.assertIn(ID,condition)
                    self.assertNotIn(ORG,condition)
                    self.assertTrue(condition.startswith('${{ ('+NAME+' && '+ID+') && (') or condition=='${{ '+NAME+' && '+ID+' }}')
                    count+=1
        self.assertEqual(count,61)

    def test_selected_source_jobs_have_only_exact_org_pair_and_actor(self):
        for filename in SELECTED:
            d=yaml.safe_load((ROOT/'.github/workflows'/filename).read_text())
            first=next(iter(d['jobs'].values()))['if']
            for marker in [NAME,ID,ORG,ORGID,"github.actor_id == '337939899'","github.triggering_actor == 'reihlinstinct'",'github.run_attempt == 1']:
                self.assertIn(marker,first)
            self.assertNotIn('schedule',d.get('on',d.get(True,{})))

class TrialPinIsolationTest(unittest.TestCase):
    def test_exact_guarded_trial_pins_only(self):
        import check_repository
        text=(ROOT/'.github/workflows/supervised-api-trial.yml').read_text()
        self.assertTrue(check_repository.trial_job_pinned(text))
        for before,after in [("github.repository_id == '1411863751'","github.repository_id == '1475764912'"),
                             ("&& (github.ref", "|| (github.ref"),
                             ("GPS_ONLY_ONCE", "OTHER"),
                             ("private_data_commit == '", "private_data_commit != '"),
                             ("approved_outer_sha256 == '", "approved_outer_sha256 != '")]:
            with self.subTest(change=before):
                self.assertNotEqual(text,text.replace(before,after))
                self.assertFalse(check_repository.trial_job_pinned(text.replace(before,after)))

if __name__=='__main__':unittest.main()
