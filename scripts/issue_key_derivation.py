"""Inactive domain-separated CI identity derivation from existing custody material.

Does not provision, rotate or persist a secret. The caller must authenticate the existing
TRIAL_DATA_KEY custody and retain old key versions across any future rotation.
"""
import hashlib
import hmac
from live_batch_input import need


def identity_key(password):
    need(isinstance(password,bytes) and len(password)>=16,'existing CI custody material unavailable')
    return hmac.new(password,b'parking-report/ci-issue-identity/v1',hashlib.sha256).digest()
