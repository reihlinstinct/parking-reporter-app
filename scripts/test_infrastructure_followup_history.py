import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from test_infrastructure_followup import Ports
from test_approved_batch_history import HistoryTest
from supervised_api_trial import encrypt_record
from approved_batch_history import reconcile
from infrastructure_followup_history import admit
from infrastructure_followup_package import validate_package
from build_report_batch_package import build


class FollowupHistoryTests(unittest.TestCase):
    git=HistoryTest.git
    write=HistoryTest.write
    tearDown=HistoryTest.tearDown
    def setUp(self):
        HistoryTest.setUp(self)
        self.p=Ports();self.folder='reports/synthetic-parent';self.raw=b'\xff\xd8original-0';self.out=b'\xff\xd8outgoing-0'
        self.sha=hashlib.sha256(self.raw).hexdigest();self.assertEqual(self.sha,self.p.parent['manifest']['originals'][0]['sha256'])
        self.claim='api-trials/'+self.sha+'.aesgcm'
        encrypted=encrypt_record(self.p.parent,self.password)
        self.rev=hashlib.sha1(b'blob '+str(len(encrypted)).encode()+b'\x00'+encrypted).hexdigest()
        self.p.link['parentRevision']=self.rev
        self.write(self.claim,encrypted)
        self.write(self.folder+'/receipt.json',json.dumps(self.p.parent).encode())
        self.write(self.folder+'/report.json',json.dumps(dict(original_sha256=self.sha,submission=dict(case=self.p.parent['case']),approved_description=self.p.parent['manifest']['report']['text'])).encode())
        self.write(self.folder+'/original.jpg',self.raw);self.write(self.folder+'/approved.jpg',self.out)
        self.pin=dict(originalSha256=self.sha,claimRevision=self.rev,archiveFolder=self.folder)
        from approved_report_batch import history_trials
        self.trials=history_trials([self.p.manifest])
        self.oids={hashlib.sha256(b).hexdigest():hashlib.sha1(b'blob '+str(len(b)).encode()+b'\x00'+b).hexdigest() for b in [self.raw,self.out]}

    def snapshot(self):
        from audit_legacy_history import Snapshot
        self.git('add','.');self.git('-c','commit.gpgsign=false','commit','--allow-empty','-qm','synthetic')
        return Snapshot(self.root,self.git('rev-parse','HEAD'))

    def admission(self,snap=None):
        snap=snap or self.snapshot()
        return admit([snap,snap],self.trials,self.password,self.oids,self.pin,self.p.manifest,self.p.link)

    def test_parent_admitted_readonly_ordinary_route_still_refuses(self):
        s=self.snapshot();before=copy.deepcopy(s.entries);parent,revision,result=self.admission(s)
        self.assertEqual(parent,self.p.parent);self.assertEqual(revision,self.rev);self.assertEqual(s.entries,before)
        with self.assertRaises(ValueError):reconcile([s,s],self.trials,self.password,self.oids)

    def test_other_parent_metadata_alias_is_not_redacted(self):
        path=self.folder+'/report.json';doc=json.loads((self.root/path).read_text())
        doc['unrelated_original_alias']=self.sha;self.write(path,json.dumps(doc).encode())
        with self.assertRaises(ValueError):self.admission()

    def test_changed_parent_approved_photo_refuses(self):
        self.write(self.folder+'/approved.jpg',self.out+b'changed')
        with self.assertRaises(ValueError):self.admission()

    def test_forged_archive_receipt_refuses(self):
        doc=copy.deepcopy(self.p.parent);doc['case']['WebCaseIdInCRM']='other'
        self.write(self.folder+'/receipt.json',json.dumps(doc).encode())
        with self.assertRaises(ValueError):self.admission()

    def test_unknown_parent_member_refuses(self):
        self.write(self.folder+'/unexpected.json',b'{}')
        with self.assertRaises(ValueError):self.admission()

    def test_unrelated_alias_not_exempted(self):
        self.write('requests/unrelated/report.json',json.dumps(dict(originalSha256=self.sha)).encode())
        with self.assertRaises(ValueError):self.admission()

    def test_existing_followup_holds_even_corrupt(self):
        self.write('infrastructure-followups/'+self.sha+'.aesgcm',b'bad')
        with self.assertRaises(ValueError):self.admission()

    def test_parent_archive_and_pin_mismatches_hold(self):
        for field,value in [('claimRevision','b'*40),('archiveFolder','reports/missing'),('originalSha256','b'*64)]:
            old=copy.deepcopy(self.pin);self.pin[field]=value
            with self.assertRaises(ValueError):self.admission()
            self.pin=old
        self.write(self.folder+'/original.jpg',self.raw+b'changed')
        with self.assertRaises(ValueError):self.admission()

    def test_second_snapshot_conflict_holds(self):
        a=self.snapshot();self.write(self.folder+'/receipt.json',b'{}');b=self.snapshot()
        with self.assertRaises(ValueError):admit([a,b],self.trials,self.password,self.oids,self.pin,self.p.manifest,self.p.link)

    def test_ordinary_history_scans_other_followup_alias(self):
        self.write('infrastructure-followups/'+'b'*64+'.aesgcm',encrypt_record(dict(alias=self.sha),self.password))
        with self.assertRaises(ValueError):self.admission()

    def test_package_v3_cannot_enter_ordinary_validator(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'original.jpg').write_bytes(self.raw);(root/'approved.jpg').write_bytes(self.out)
            report=copy.deepcopy(self.p.manifest['report']);del report['photos']
            normal=root/'normal.zip';build(dict(cases=[dict(report=report,originals=['original.jpg'],outgoing=['approved.jpg'])]),normal,root)
            path=root/'followup.zip'
            with zipfile.ZipFile(normal) as src,zipfile.ZipFile(path,'x') as dst:
                for n in src.namelist():
                    data=src.read(n)
                    if n=='manifest.json':
                        h=json.loads(data);h.update(schemaVersion=3,infrastructureFollowup=dict(parent=self.pin,link=self.p.link));data=json.dumps(h).encode()
                    dst.writestr(n,data)
            values=validate_package(path);self.assertEqual(values[-1]['parent'],self.pin)
            from approved_report_batch import validate_batch_package
            with self.assertRaises(ValueError):validate_batch_package(path)

if __name__=='__main__':unittest.main()
