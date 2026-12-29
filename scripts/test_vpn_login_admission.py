"""Synthetic admission tests. No municipal requests or private data."""
from datetime import datetime, timezone
import unittest
from vpn_login_admission import validate


class AdmissionTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 25, 4, 0, tzinfo=timezone.utc)
        self.env = dict(GITHUB_REPOSITORY='reihlinstinct/parking-reporter-app',
                        GITHUB_REPOSITORY_ID='1411863751', GITHUB_REF='refs/heads/main',
                        GITHUB_ACTOR_ID='337939899', GITHUB_TRIGGERING_ACTOR='reihlinstinct',
                        GITHUB_RUN_ATTEMPT='1', GITHUB_EVENT_NAME='workflow_dispatch',
                        CONFIRM_INPUT='READ_ONLY_LOGIN', PROBE_SOURCE_SHA='a' * 40,
                        GITHUB_SHA='a' * 40, PROBE_EXPIRES_AT='2026-11-25T04:20:00Z')

    def test_valid_exact_attempt(self):
        validate(self.env, self.now)

    def test_every_boundary_refuses_missing_or_changed(self):
        for key in self.env:
            for replacement in ['', 'invalid']:
                with self.subTest(key=key, replacement=replacement):
                    changed = {**self.env, key: replacement}
                    with self.assertRaises(ValueError):
                        validate(changed, self.now)

    def test_valid_probe_sha_must_equal_running_commit(self):
        # Two syntactically valid but different SHAs must refuse via the
        # equality binding, not the format regex (secondary review, PR #1081).
        with self.assertRaises(ValueError):
            validate({**self.env, 'PROBE_SOURCE_SHA': 'b' * 40}, self.now)
        # The other direction of the same binding: the run's SHA moves away from a valid probe SHA.
        with self.assertRaises(ValueError):
            validate({**self.env, 'GITHUB_SHA': 'b' * 40}, self.now)

    def test_expiry_is_future_and_bounded(self):
        for expiry in ['2026-11-25T04:00:00Z', '2026-11-25T03:59:59Z',
                       '2026-11-25T04:30:01Z', '2026-11-25T04:20:00+00:00',
                       '2026-99-25T04:20:00Z']:
            with self.subTest(expiry=expiry), self.assertRaises(ValueError):
                validate({**self.env, 'PROBE_EXPIRES_AT': expiry}, self.now)


if __name__ == '__main__':
    unittest.main()
