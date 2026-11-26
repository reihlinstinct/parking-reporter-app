import unittest
from issue_key_derivation import identity_key
class DerivationTests(unittest.TestCase):
 def test_stable_and_secret_bound(self):
  self.assertEqual(identity_key(b'synthetic-password'),identity_key(b'synthetic-password'))
  self.assertEqual(32,len(identity_key(b'synthetic-password')))
  self.assertNotEqual(identity_key(b'synthetic-password'),identity_key(b'other-synthetic-password'))
 def test_missing_custody_refuses(self):
  for value in [None,'synthetic-password',b'short']:
   with self.assertRaises(ValueError):identity_key(value)
if __name__=='__main__':unittest.main()
