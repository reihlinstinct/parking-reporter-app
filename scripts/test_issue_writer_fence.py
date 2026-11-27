import unittest
from issue_writer_fence import WriterFence
class FenceTests(unittest.TestCase):
 def test_only_exact_acknowledged_own_path_progress(self):
  f=WriterFence({'reports/synthetic.json':'a'*40},{'ledger.json':'b'*40})
  f.acknowledge('c'*64,None,'d'*40)
  f.check({'reports/synthetic.json':'a'*40,'api-issues/'+'c'*64+'.aesgcm':'d'*40},{'ledger.json':'b'*40})
  with self.assertRaises(ValueError):f.check({'reports/synthetic.json':'e'*40,'api-issues/'+'c'*64+'.aesgcm':'d'*40},{'ledger.json':'b'*40})
  with self.assertRaises(ValueError):f.acknowledge('c'*64,None,'e'*40)
 def test_unrelated_claim_or_ledger_change_refuses(self):
  f=WriterFence({}, {'ledger.json':'b'*40})
  with self.assertRaises(ValueError):f.check({'api-trials/'+'a'*64+'.aesgcm':'c'*40},{'ledger.json':'b'*40})
  with self.assertRaises(ValueError):f.check({}, {'ledger.json':'c'*40})
if __name__=='__main__':unittest.main()
