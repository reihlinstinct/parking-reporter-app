"""Synthetic decision-v2 fixtures. No live services or real reporter data."""
import copy
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch
spec = importlib.util.spec_from_file_location('decision_gate', Path(__file__).resolve().parents[1] / 'scripts/ci/review_gate.py')
g = importlib.util.module_from_spec(spec); spec.loader.exec_module(g)
OLD, HEAD = 'a' * 40, 'b' * 40
REPO = 'owner/repo'
WHY = 'Read the complete affected source and all relevant caller paths.'


def review(rid=1, sha=HEAD, state='COMMENTED', body='Conditional result, with observations.'):
    return dict(id=rid, commit_id=sha, state=state, body=body, user=dict(login='reihl-poke', type='User'))


def comparison():
    return dict(status='ahead', total_commits=1, commits=[{'sha':HEAD}], files=[dict(filename='tests/synthetic.py', status='modified', sha='c'*40, additions=1, deletions=1, changes=2, patch='@@ synthetic fixture')])


def finding(fid='one', source='body', material=False, action='rejected'):
    return dict(id=fid, source=source, material=material, action=action, rationale=WHY)


def inventory(r, findings=None):
    return dict(review_id=r['id'], evidence_sha256=g.evidence_hash(r, []), findings=findings or [finding()])


def record(r, head=HEAD):
    return dict(review_id=r['id'], reviewed_sha=r['commit_id'], head=head,
        evidence_sha256=g.evidence_hash(r, []), coverage_complete=True, coverage_rationale=WHY,
        complete_inventory=True, reviews=[inventory(r)])


def comment(record, cid=100):
    return dict(id=cid, user=dict(login='reihlinstinct', type='User'), body=g.DECISION_PREFIX+json.dumps(record))


class DecisionTest(unittest.TestCase):
    def setUp(self):
        self.r = review(); self.record = record(self.r); self.comments=[]; self.issues={}; self.comparisons={}; self.reviews=[self.r]; self.extra=[]
    def result(self):
        return g.split_evaluate(HEAD, self.reviews, 'author', self.comments, self.extra+[comment(self.record)], self.issues, REPO, self.comparisons)
    def test_conditional_changes_requested_approved_count_without_reviewer_satisfaction(self):
        for state in ('COMMENTED','CHANGES_REQUESTED','APPROVED'):
            self.r['state']=state; self.record=record(self.r)
            self.assertEqual(self.result()[:2], (True, True))
    def test_new_revision_keeps_review_after_actual_nonmaterial_delta(self):
        self.r['commit_id']=OLD; self.record=record(self.r); self.comparisons[(OLD,HEAD)]=comparison()
        self.record['delta']=dict(material=False, rationale=WHY, sha256=g.comparison_hash(comparison()))
        self.assertEqual(self.result()[:2], (True,True))
        for field,value in [('material',True),('sha256','wrong'),('rationale','short')]:
            original=self.record['delta'][field]; self.record['delta'][field]=value
            self.assertFalse(self.result()[0]); self.record['delta'][field]=original
    def test_delta_digest_changes_when_real_diff_changes(self):
        a=comparison(); b=copy.deepcopy(a); b['files'][0]['sha']='d'*40
        self.assertNotEqual(g.comparison_hash(a),g.comparison_hash(b))
    def test_compare_rejects_truncation_divergence_and_unrelated(self):
        for field,value in [('total_commits',251),('commits',[]),('files',[{}]*300),('status','diverged'),('status','behind')]:
            a=comparison();a[field]=value;self.assertIsNone(g.comparison_hash(a))
    def test_empty_source_only_coverage_not_automatically_true(self):
        self.record['coverage_complete']=False; self.assertFalse(self.result()[0])
        self.record['coverage_complete']=True;self.record['coverage_rationale']='';self.assertFalse(self.result()[0])
        self.r['body']='';self.record=record(self.r);self.assertFalse(self.result()[0])
    def test_identity_bot_self_untrusted_and_dismissed_rejected(self):
        for changes in [dict(user=dict(login='unknown',type='User')),dict(user=dict(login='author',type='User')),dict(user=dict(login='reihl-poke',type='Bot')),dict(state='DISMISSED')]:
            self.r=review();self.r.update(changes);self.record=record(self.r);self.reviews=[self.r];self.assertFalse(self.result()[0])
    def test_no_task_agent_independence_or_proxy(self):
        self.r['body']='Instinct task agent, not independent';self.record=record(self.r);self.assertFalse(self.result()[0])
    def test_review_edit_revokes_coverage(self):
        self.r['body']+=' changed';self.assertFalse(self.result()[0])
    def test_inline_added_or_edited_invalidates_evidence(self):
        self.comments=[dict(id=7,pull_request_review_id=1,body='Finding',path='synthetic',line=1)]
        self.assertFalse(self.result()[0])
    def test_complete_inline_inventory_required(self):
        self.comments=[dict(id=7,pull_request_review_id=1,body='Finding',path='synthetic',line=1)]
        h=g.evidence_hash(self.r,self.comments);self.record['evidence_sha256']=h;self.record['reviews'][0]['evidence_sha256']=h
        self.assertEqual(self.result()[:2],(True,False))
        self.record['reviews'][0]['findings'].append(finding('two','7'));self.assertEqual(self.result()[:2],(True,True))
    def test_untrusted_decision_never_grants(self):
        c=comment(self.record);c['user']['login']='unknown'
        self.assertEqual(g.split_evaluate(HEAD,[self.r],'author',[],[c],{},REPO,{})[:2],(False,False))
    def test_malformed_latest_trusted_decision_revokes(self):
        self.extra=[comment(self.record,99)];self.record=None;self.assertFalse(self.result()[0])
    def test_new_revision_decision_is_required(self):
        self.record['head']=OLD;self.assertFalse(self.result()[0])
    def test_missing_response_does_not_fail_review_presence(self):
        self.record['reviews']=[];self.assertEqual(self.result()[:2],(True,False))
    def test_unresolved_blocking_risk_blocks_disposition_only(self):
        self.record['reviews'][0]['findings'][0]['action']='blocking';self.assertEqual(self.result()[:2],(True,False))
    def test_finding_reason_and_unique_identity_required(self):
        f=self.record['reviews'][0]['findings'][0]
        for field,value in [('rationale',''),('material',None),('action','approved'),('id','')]:
            old=f[field];f[field]=value;self.assertFalse(self.result()[1]);f[field]=old
        self.record['reviews'][0]['findings'].append(copy.deepcopy(f));self.assertFalse(self.result()[1])
    def test_deferred_nonmaterial_needs_actual_open_same_repo_issue(self):
        f=self.record['reviews'][0]['findings'][0];f.update(action='deferred',issue=42,proposed_fix=WHY)
        self.assertFalse(self.result()[1]);self.issues[42]=dict(number=42,state='open',repository_url='https://api.github.com/repos/'+REPO,body=WHY)
        self.assertTrue(self.result()[1])
        for field,value in [('state','closed'),('repository_url','wrong'),('body','edited'),('pull_request',{})]:
            old=copy.deepcopy(self.issues[42]);self.issues[42][field]=value;self.assertFalse(self.result()[1]);self.issues[42]=old
    def test_material_cannot_self_clear_on_same_revision(self):
        f=self.record['reviews'][0]['findings'][0];f.update(material=True,action='resolved',tests_verified=True,test_evidence=WHY,fresh_review_id=1)
        self.assertEqual(self.result()[:2],(True,False))
    def material_cycle(self):
        original=review(1,OLD);fresh=review(2,HEAD);oldrec=record(original,OLD)
        oldrec['reviews'][0]['findings'][0].update(material=True,action='blocking')
        self.extra=[comment(oldrec,90)];self.r=fresh;self.reviews=[original,fresh];self.record=record(fresh)
        f=finding(material=True,action='resolved');f.update(fresh_review_id=2,tests_verified=True,test_evidence=WHY)
        self.record['reviews'].append(inventory(original,[f]));self.comparisons[(OLD,HEAD)]=comparison()
    def test_material_fix_tests_and_new_independent_review_closes_cycle(self):
        self.material_cycle();self.assertEqual(self.result()[:2],(True,True))
        f=self.record['reviews'][1]['findings'][0]
        for field,value in [('tests_verified',False),('fresh_review_id',1),('action','rejected'),('test_evidence','')]:
            old=f[field];f[field]=value;self.assertFalse(self.result()[1]);f[field]=old
    def test_material_history_cannot_be_hidden_reclassified_or_renamed(self):
        self.material_cycle();f=self.record['reviews'][1]['findings'][0]
        f.update(material=False,action='rejected');self.assertFalse(self.result()[1])
        f.update(id='renamed');self.assertFalse(self.result()[1])
        self.record['reviews'].pop();self.assertFalse(self.result()[1])
    def test_any_other_current_review_needs_response(self):
        self.reviews.append(review(3));self.assertFalse(self.result()[1])
    def test_primary_duplicate_review_inventory_rejected(self):
        self.record['reviews'].append(self.record['reviews'][0]);self.assertFalse(self.result()[1])


def gql_review_node(r):
    kind = 'Bot' if r['user'].get('type') == 'Bot' else 'User'
    return {'databaseId': r['id'], 'body': r['body'], 'state': r['state'],
            'author': {'login': r['user']['login'], '__typename': kind},
            'commit': {'oid': r['commit_id']},
            'comments': {'pageInfo': {'hasNextPage': False}, 'nodes': []}}


def gql_comment_node(c):
    return {'databaseId': c['id'], 'body': c['body'],
            'author': {'login': c['user']['login'], '__typename': 'User'}}


def node(r, rec, head=HEAD):
    comments = [] if rec is None else [gql_comment_node(comment(rec))]
    return {'number': 123, 'headRefOid': head,
            'author': {'login': 'author', '__typename': 'User'},
            'headRef': {'target': {'status': {'contexts': []}}},
            'reviews': {'pageInfo': {'hasPreviousPage': False}, 'nodes': [gql_review_node(r)]},
            'comments': {'pageInfo': {'hasPreviousPage': False}, 'nodes': comments}}


class WriterClient:
    """update() reads PR data only from the two batched snapshots; lazy REST reads are
    limited to decision-record issues and compares, which the fixtures supply."""
    def __init__(self, issues=None, comparisons=None):
        self.statuses = []; self.issue_reads = 0; self.compare_reads = 0
        self.issues = issues or {}; self.comparisons = comparisons or {}
    def status(self, head, state, reason, context=g.CONTEXT):
        self.statuses.append((context, head, state))
    def api(self, path, data=None):
        if path.startswith('/issues/'):
            self.issue_reads += 1
            value = self.issues[int(path.split('/issues/')[1])]
            return value() if callable(value) else copy.deepcopy(value)
        if path.startswith('/compare/'):
            self.compare_reads += 1
            value = self.comparisons[path]
            return value() if callable(value) else copy.deepcopy(value)
        raise AssertionError('unexpected REST read ' + path)


def run_update(client, first, second=None):
    second = second if second is not None else first
    return g.update(client, g.shape_node(copy.deepcopy(first)), g.shape_node(copy.deepcopy(second)))


class WriterTest(unittest.TestCase):
    def test_real_writer_publishes_two_facts_and_combined_compatibility(self):
        r = review(); rec = record(r)
        c = WriterClient()
        run_update(c, node(r, rec))
        self.assertEqual(c.statuses[-3:], [(ctx, HEAD, 'success') for ctx in (g.REVIEW_CONTEXT, g.DECISION_CONTEXT, g.CONTEXT)])
    def test_missing_disposition_no_longer_blocks_when_a_review_exists(self):
        r = review(); rec = record(r); rec['reviews'] = []
        c = WriterClient()
        run_update(c, node(r, rec))
        self.assertEqual([x[2] for x in c.statuses[-3:]], ['success', 'success', 'success'])
    def test_source_movement_and_review_edit_fail_all_closed(self):
        r = review(); rec = record(r)
        c = WriterClient()
        run_update(c, node(r, rec), node(r, rec, head=OLD))
        self.assertFalse(any(x[2] == 'success' for x in c.statuses))
        c = WriterClient()
        edited = node(r, rec); edited['reviews']['nodes'][0]['body'] += ' edit'
        run_update(c, node(r, rec), edited)
        self.assertFalse(any(x[2] == 'success' for x in c.statuses))
    def test_missing_record_passes_when_a_review_exists(self):
        c = WriterClient()
        run_update(c, node(review(), {}))
        self.assertEqual([x[2] for x in c.statuses[-3:]], ['success'] * 3)

if __name__=='__main__':unittest.main()

class AdditionalSafetyTest(DecisionTest):
    def test_newer_dismissal_revokes_prior_coverage(self):
        self.reviews.append(review(3,state='DISMISSED'));self.assertFalse(self.result()[0])
    def test_primary_review_body_hash_cannot_be_reused_after_edit(self):
        self.r['body']='Different source coverage';self.assertFalse(self.result()[0])
    def test_material_fresh_cycle_needs_actual_changed_files(self):
        self.material_cycle();self.comparisons[(OLD,HEAD)]['files']=[];self.assertFalse(self.result()[1])
    def test_material_review_by_author_cannot_close_cycle(self):
        self.material_cycle();self.reviews[1]['user']['login']='author';self.assertFalse(self.result()[0])
    def test_missing_comparison_keeps_old_review_from_auto_counting(self):
        self.r['commit_id']=OLD;self.record=record(self.r);self.assertFalse(self.result()[0])
    def test_same_head_does_not_accept_unneeded_delta_attestation(self):
        self.record['delta']=dict(material=False,rationale=WHY,sha256='unbound');self.assertFalse(self.result()[0])

class WriterEvidenceTest(unittest.TestCase):
    def test_live_issue_edits_between_snapshots_revoke(self):
        r = review(); rec = record(r)
        rec['reviews'][0]['findings'][0].update(action='deferred', issue=42, proposed_fix=WHY)
        reads = []
        def issue42():
            reads.append(1)
            return dict(number=42, state='open', repository_url='https://api.github.com/repos/' + REPO,
                        body=WHY if len(reads) == 1 else 'Edited')
        c = WriterClient(issues={42: issue42})
        run_update(c, node(r, rec))
        self.assertEqual(c.issue_reads, 2)
        self.assertFalse(any(x[2] == 'success' for x in c.statuses))
    def test_live_compare_hash_and_second_snapshot_unchanged_required(self):
        for mutate in (False, True):
            r = review(sha=OLD); rec = record(r)
            rec['delta'] = dict(material=False, rationale=WHY, sha256=g.comparison_hash(comparison()))
            reads = []
            def compare():
                reads.append(1)
                result = comparison()
                if mutate and len(reads) > 1:
                    result['files'][0]['sha'] = 'd' * 40
                return result
            c = WriterClient(comparisons={'/compare/' + OLD + '...' + HEAD: compare})
            run_update(c, node(r, rec))
            self.assertEqual(c.compare_reads, 2)
            self.assertEqual(c.statuses[-1][2], 'failure' if mutate else 'success')
