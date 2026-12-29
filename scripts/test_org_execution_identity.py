"""Synthetic tests only. No accounts, credentials, network or city effects."""
import unittest
import urllib.error
from unittest.mock import patch
import submission_branch as s
import approved_batch_worker as w
from test_submission_branch import SourceTest as Single
from test_approved_batch_worker import SourceTest as Batch

ORG='civic-form-tools/parking-reporter-app'
ORG_ID='1475764912'

class MirrorIdentityTest(unittest.TestCase):
    def test_exact_pairs_only(self):
        for name,rid in s.EXECUTION_REPOSITORIES.items():
            self.assertTrue(s.execution_identity({'GITHUB_REPOSITORY':name,'GITHUB_REPOSITORY_ID':rid}))
        for env in [{},{'GITHUB_REPOSITORY':ORG},
                    {'GITHUB_REPOSITORY':ORG,'GITHUB_REPOSITORY_ID':s.REPOSITORY_ID},
                    {'GITHUB_REPOSITORY':s.REPOSITORY,'GITHUB_REPOSITORY_ID':ORG_ID},
                    {'GITHUB_REPOSITORY':'fork/parking-reporter-app','GITHUB_REPOSITORY_ID':ORG_ID}]:
            self.assertFalse(s.execution_identity(env))

    def test_source_and_execution_reads_cannot_swap_namespaces(self):
        env={'GITHUB_REPOSITORY':ORG,'GITHUB_REPOSITORY_ID':ORG_ID}
        with patch.object(s,'_github_read',return_value={}) as read:
            s.github_read('/commits/a/status',env)
            self.assertEqual(read.call_args.args[0],s.REPOSITORY)
            s.github_execution_read('/git/ref/heads/main',env)
            self.assertEqual(read.call_args.args[0],ORG)
        with self.assertRaises(ValueError):s.github_execution_read('/x',{})

    def test_single_mirror_checks_original_ci_and_exact_execution_ref(self):
        case=Single();case.setUp()
        env=dict(case.env,GITHUB_REPOSITORY=ORG,GITHUB_REPOSITORY_ID=ORG_ID)
        with patch.object(s,'github_execution_read',return_value={'object':{'sha':'a'*40}}) as ex:
            case.guard(env=env)
            self.assertEqual(ex.call_args.args[0],'/git/ref/heads/submission/'+'b'*24)
        with patch.object(s,'github_execution_read',return_value={'object':{'sha':'f'*40}}):
            with self.assertRaises(ValueError):case.guard(env=env)
        with patch.object(s,'github_execution_read',return_value={'object':{'sha':'a'*40}}):
            with self.assertRaises(ValueError):case.guard(env=env,checks=case.checks[:-1])
            with self.assertRaises(ValueError):case.guard(env=dict(env,GITHUB_RUN_ATTEMPT='2'))
            with self.assertRaises(ValueError):case.guard(env=dict(env,TRIAL_OTHER_WRITERS_FENCED='NO'))

    def test_batch_mirror_checks_both_mains_and_original_ci(self):
        case=Batch();case.setUp()
        changes={'GITHUB_REPOSITORY':ORG,'GITHUB_REPOSITORY_ID':ORG_ID}
        with patch.object(w,'github_execution_read',return_value={'object':{'sha':'a'*40}}):
            case.guard(changes)
            with self.assertRaises(ValueError):case.guard(changes,head='f'*40)
            with self.assertRaises(ValueError):case.guard(changes,checks=case.checks[:-1])
        with patch.object(w,'github_execution_read',return_value={'object':{'sha':'f'*40}}):
            with self.assertRaises(ValueError):case.guard(changes)

class MirrorReadFailureTest(unittest.TestCase):
    def test_cross_repo_read_failure_is_not_retried_or_fallback(self):
        case=Single();case.setUp()
        env=dict(case.env,GITHUB_REPOSITORY=ORG,GITHUB_REPOSITORY_ID=ORG_ID)
        for code in (403,404):
            calls=[]
            def fail(path, env):
                calls.append(path)
                raise urllib.error.HTTPError('https://api.github.com/repos/original',code,'synthetic',None,None)
            with patch.object(s,'github_execution_read') as execution:
                with self.assertRaises(urllib.error.HTTPError):self._single_fail(case,env,fail)
                execution.assert_not_called()
                self.assertEqual(len(calls),1)

    def _single_fail(self,case,env,read):
        original=s.pin_inputs
        with patch.object(s,'pin_inputs',side_effect=lambda e:original(e,case.now)):
            s.source_guard(env,read)

    def test_batch_cross_repo_read_failure_stops_before_execution_read(self):
        case=Batch();case.setUp()
        env=dict(case.env,GITHUB_REPOSITORY=ORG,GITHUB_REPOSITORY_ID=ORG_ID)
        original=w.pin_inputs
        with patch.object(w,'pin_inputs',side_effect=lambda e:original(e,case.now)), patch.object(w,'github_execution_read') as execution:
            with self.assertRaises(urllib.error.HTTPError):
                w.source_guard(env,lambda *a:(_ for _ in ()).throw(urllib.error.HTTPError('https://api.github.com/repos/original',404,'synthetic',None,None)))
            execution.assert_not_called()

    def test_org_explicit_fallback_remains_original_tag_review_and_ci_bound(self):
        case=Single();case.setUp()
        env=dict(case.env,GITHUB_REPOSITORY=ORG,GITHUB_REPOSITORY_ID=ORG_ID,
                 SUBMISSION_SOURCE_SHA='a'*40,SUBMISSION_SOURCE_POLICY='pinned-known-good',SUBMISSION_FALLBACK_PIN='9'*40)
        paths=[]
        with patch.object(s,'github_execution_read',return_value={'object':{'sha':'a'*40}}):
            case.guard(env=env,paths=paths,main='d'*40)
            self.assertIn('/git/tags/'+'9'*40,paths)
            self.assertIn('/commits/'+'a'*40+'/status?per_page=100',paths)
            with self.assertRaises(ValueError):case.guard(env=env,tag={})
            with self.assertRaises(ValueError):case.guard(env=env,checks=case.checks[:-1])
        with patch.object(s,'github_execution_read',return_value={'object':{'sha':'f'*40}}):
            with self.assertRaises(ValueError):case.guard(env=env)

if __name__=='__main__':unittest.main()
