"""Synthetic, offline VPN-first regression. No tunnel or municipal connection."""
import importlib.util
import ipaddress
import json
from pathlib import Path
import socket
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('trial_l2tp', ROOT / 'trial/l2tp.py')
vpn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vpn)

class VpnSubmitTest(unittest.TestCase):
    def test_down_preserves_untracked_and_replaced_host_configuration(self):
        import hashlib, hmac
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'run'; root.mkdir()
            matching = Path(directory) / 'matching'; matching.write_bytes(b'synthetic-written')
            changed = Path(directory) / 'changed'; changed.write_bytes(b'synthetic-replacement')
            untouched = Path(directory) / 'untouched'; untouched.write_bytes(b'synthetic-existing')
            key = b'k' * 32
            (root / 'cleanup-key').write_bytes(key)
            tag = hmac.new(key, b'match\x00' + matching.read_bytes(), hashlib.sha256).hexdigest()
            (root / 'generated-config.json').write_text(json.dumps({'match': tag, 'changed': '0' * 64, '../../untrusted': '0' * 64}))
            with patch.object(vpn, 'ROOT', root), patch.object(vpn, 'run'), patch.object(vpn, 'config_destinations', return_value={'match': matching, 'changed': changed, 'untouched': untouched}):
                vpn.down()
            self.assertFalse(matching.exists())
            self.assertEqual(b'synthetic-replacement', changed.read_bytes())
            self.assertEqual(b'synthetic-existing', untouched.read_bytes())

    def test_missing_or_wrong_cleanup_key_preserves_generated_host_configuration(self):
        import hashlib, hmac, tempfile
        for key_file in (None, b'short', b'x' * 32):
            with self.subTest(key_present=key_file is not None), tempfile.TemporaryDirectory() as directory:
                root = Path(directory) / 'run'; root.mkdir()
                host = Path(directory) / 'host'; host.write_bytes(b'synthetic-credential-config')
                tag = hmac.new(b'k' * 32, b'host\x00' + host.read_bytes(), hashlib.sha256).hexdigest()
                (root / 'generated-config.json').write_text(json.dumps({'host': tag}))
                if key_file is not None: (root / 'cleanup-key').write_bytes(key_file)
                with patch.object(vpn, 'ROOT', root), patch.object(vpn, 'run'), patch.object(vpn, 'config_destinations', return_value={'host': host}):
                    vpn.down()
                self.assertTrue(host.exists())
                self.assertFalse(root.exists())

    def test_malformed_inventory_tags_do_not_abort_remaining_owned_cleanup(self):
        import hashlib, hmac, tempfile
        for bad in (None, 7, [], {}, True, 'é' * 64, 'x' * 64, '0' * 63):
            with self.subTest(tag=bad), tempfile.TemporaryDirectory() as directory:
                root = Path(directory) / 'run'; root.mkdir()
                bad_path = Path(directory) / 'bad'; bad_path.write_bytes(b'preexisting')
                good = Path(directory) / 'good'; good.write_bytes(b'owned')
                unrelated = Path(directory) / 'unrelated'; unrelated.write_bytes(b'host')
                key = b'k' * 32
                (root / 'cleanup-key').write_bytes(key)
                tag = hmac.new(key, b'good\x00owned', hashlib.sha256).hexdigest()
                (root / 'generated-config.json').write_text(json.dumps({'bad': bad, 'good': tag}))
                with patch.object(vpn, 'ROOT', root), patch.object(vpn, 'run'), patch.object(vpn, 'config_destinations', return_value={'bad': bad_path, 'good': good}):
                    vpn.down()
                self.assertEqual(bad_path.read_bytes(), b'preexisting')
                self.assertFalse(good.exists())
                self.assertEqual(unrelated.read_bytes(), b'host')
                self.assertFalse(root.exists())

    def test_nonobject_inventory_preserves_host_files_and_removes_runtime(self):
        import tempfile
        for bad in (None, [], ['host'], 7, 'host'):
            with self.subTest(inventory=bad), tempfile.TemporaryDirectory() as directory:
                root = Path(directory) / 'run'; root.mkdir()
                host = Path(directory) / 'host'; host.write_bytes(b'preexisting')
                (root / 'cleanup-key').write_bytes(b'k' * 32)
                (root / 'generated-config.json').write_text(json.dumps(bad))
                with patch.object(vpn, 'ROOT', root), patch.object(vpn, 'run'), patch.object(vpn, 'config_destinations', return_value={'host': host}):
                    vpn.down()
                self.assertEqual(host.read_bytes(), b'preexisting')
                self.assertFalse(root.exists())

    def test_private_destinations_rejected_before_tunnel_start(self):
        with patch.object(vpn, 'run') as run:
            vpn.isolate_private_networks()
        calls = [c.args for c in run.call_args_list]
        self.assertEqual(calls[0], ('iptables', '-N', 'PARK106LAN'))
        self.assertEqual(calls[-1], ('iptables', '-I', 'OUTPUT', '1', '-o', 'ppp42', '-j', 'PARK106LAN'))
        for target in ['10.1.2.3', '172.16.0.1', '192.168.1.1', '169.254.1.1', '100.64.1.1']:
            self.assertTrue(any(ipaddress.ip_address(target) in ipaddress.ip_network(n) for n in vpn.PRIVATE_NETWORKS))
        self.assertTrue(all(c[-1] == 'REJECT' for c in calls[1:-1]))
        with patch.object(vpn, 'run', side_effect=vpn.TunnelError('synthetic')):
            with self.assertRaises(vpn.TunnelError):
                vpn.isolate_private_networks()

    def test_teardown_attempts_all_own_chains_despite_command_failures(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'run'; root.mkdir()
            with patch.object(vpn, 'ROOT', root), patch.object(vpn, 'run', side_effect=OSError('synthetic')) as run, patch.object(vpn, 'config_destinations', return_value={}):
                vpn.down()
            calls = [call.args for call in run.call_args_list]
            for binary in ('iptables', 'ip6tables'):
                self.assertIn((binary, '-X', 'PARK106'), calls)
            self.assertIn(('iptables', '-X', 'PARK106LAN'), calls)
            self.assertFalse(root.exists())
            # A second teardown with no run root must not mutate host state.
            with patch.object(vpn, 'ROOT', root), patch.object(vpn, 'run') as run:
                vpn.down()
                run.assert_not_called()

    def routes(self, targets, device='ppp42'):
        answers = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', (x, 443)) for x in targets]
        with patch.object(vpn.socket, 'getaddrinfo', return_value=answers), patch.object(vpn, 'run', return_value=json.dumps([{'dev': device}])) as run:
            vpn.verify_municipal_routes()
            return run.call_count

    def test_routes_all_public_targets_must_use_ppp(self):
        self.assertEqual(self.routes(['8.8.8.8', '1.1.1.1']), 2)
        for targets, dev in [([], 'ppp42'), (['192.168.1.1'], 'ppp42'), (['8.8.8.8'], 'eth0')]:
            with self.subTest(targets=targets, dev=dev), self.assertRaises(vpn.TunnelError):
                self.routes(targets, dev)
        with patch.object(vpn.socket, 'getaddrinfo', side_effect=socket.gaierror):
            with self.assertRaises(socket.gaierror):
                vpn.verify_municipal_routes()

    def test_https_killswitch_rejects_ipv6_and_unrouted_ipv4_before_tunnel(self):
        import inspect
        source = inspect.getsource(vpn.up)
        self.assertIn("['iptables','ip6tables']", source)
        self.assertIn("if binary=='iptables':run(binary,'-A','PARK106','-o','ppp42','-j','RETURN')", source)
        self.assertIn("run(binary,'-A','PARK106','-j','REJECT')", source)
        self.assertLess(source.index("stage('install_https_killswitch')"), source.index("stage('ipsec_daemon_start')"))
        self.assertIn("'--dport','443'", source)

    def test_manual_protected_submit_is_vpn_first_single_attempt(self):
        workflow = (ROOT / '.github/workflows/m0-engine-trial.yml').read_text()
        submit = workflow.split('  trial-submit:', 1)[1]
        self.assertIn("github.event_name == 'workflow_dispatch'", submit)
        self.assertIn("github.repository == 'reihlinstinct/parking-reporter-app'", submit)
        self.assertIn("github.ref == 'refs/heads/main'", submit)
        self.assertIn('github.run_attempt == 1', submit)
        self.assertIn('environment: m0-trial-submit', submit)
        self.assertNotIn('continue-on-error', submit)
        self.assertNotIn('up-bounded', submit)
        self.assertEqual(submit.count("--tests 'io.github.reihlinstinct.reporter.municipal.EngineLiveTrialTest'"), 1)
        self.assertLess(submit.index('trial_submit_preflight.sh'), submit.index('trial/l2tp.py up'))
        self.assertLess(submit.index('trial/l2tp.py up'), submit.index('Decrypt trial photo'))
        self.assertLess(submit.index('trial/l2tp.py up'), submit.index('Engine trial (single attempt'))
        cleanup = submit.split('- name: Always remove tunnel and trial plaintext')[1]
        self.assertIn('if: always()', cleanup)
        self.assertIn('trial/l2tp.py down', cleanup)
        self.assertIn('rm -f /tmp/trial-original.jpg', cleanup)
        self.assertNotIn('pull_request:', workflow)
        for name in ['SERVER', 'PSK', 'USERNAME', 'PASSWORD']:
            self.assertIn('VPN_L2TP_' + name, submit)

if __name__ == '__main__':
    unittest.main()
