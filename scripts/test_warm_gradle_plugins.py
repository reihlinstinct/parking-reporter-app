import subprocess
import re
import unittest
from unittest.mock import Mock, MagicMock
import warm_gradle_plugins as target

VERSION = '2.3.14'
RESOLUTION = f"""FAILURE: Build failed with an exception.
* What went wrong:
Plugin [id: 'com.google.devtools.ksp', version: '{VERSION}', apply: false] was not found in any of the following sources:
- Plugin Repositories (could not resolve plugin artifact 'com.google.devtools.ksp:com.google.devtools.ksp.gradle.plugin:{VERSION}')
"""


class PluginWarmTest(unittest.TestCase):
    def result(self, code, text):
        return subprocess.CompletedProcess([], code, text)

    def test_ksp_routes_exclusively_to_central_in_both_scopes(self):
        text = (target.ROOT / 'settings.gradle.kts').read_text()
        text = re.sub(r'(?m)^\s*//.*$', '', text)
        mirror = 'maven{name="GoogleMavenCentralMirror";url=uri("https://maven-central.storage-download.googleapis.com/maven2")}'
        expected_exclusive = 'exclusiveContent{forRepositories(' + mirror + ',mavenCentral(),maven{name="KspCentralAlternate";url=uri("https://repo1.maven.org/maven2")})filter{includeGroup("com.google.devtools.ksp")}}'
        def scope(name):
            match = re.search(name + r'\s*\{', text)
            self.assertIsNotNone(match)
            depth, end = 1, match.end()
            while depth and end < len(text):
                depth += (text[end] == '{') - (text[end] == '}')
                end += 1
            self.assertEqual(0, depth)
            return re.sub(r'\s+', '', text[match.end():end-1])
        self.assertEqual('repositories{' + expected_exclusive + 'google()' + mirror + 'mavenCentral()gradlePluginPortal()}', scope('pluginManagement'))
        self.assertEqual('repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)repositories{' + expected_exclusive + 'google()' + mirror + 'mavenCentral()exclusiveContent{forRepositories(maven{url=uri("https://jitpack.io")})filter{includeGroup("cz.adaptech.tesseract4android")}}}', scope('dependencyResolutionManagement'))
        self.assertNotIn('allowInsecureProtocol', text)
        self.assertNotIn('isAllowInsecureProtocol', text)
        self.assertIn('google()', text)
        self.assertIn('gradlePluginPortal()', text)
        self.assertIn('includeGroup("cz.adaptech.tesseract4android")', text)

    def test_terminal_exact_failure_probes_once_and_still_fails(self):
        run = Mock(return_value=self.result(1, RESOLUTION))
        probe = Mock()
        self.assertEqual(1, target.warm(run, Mock(), probe))
        probe.assert_called_once_with(VERSION)
        self.assertEqual(5, run.call_count)

    def test_worst_case_warm_budget_is_asserted_and_fits_the_job_limit(self):
        """Five attempts at the 180s invocation cap plus the backoff pauses is the
        longest the warm step can run before the probe. Pin it explicitly."""
        timeouts, pauses = [], []
        def run(command, **kwargs):
            timeouts.append(kwargs['timeout'])
            return self.result(1, RESOLUTION)
        self.assertEqual(1, target.warm(run, pauses.append, Mock()))
        self.assertEqual([180] * 5, timeouts)
        self.assertEqual([10, 30, 60, 120], pauses)
        worst_case = sum(timeouts) + sum(pauses)
        self.assertEqual(1120, worst_case)  # 18m40s
        self.assertLessEqual(worst_case, 20 * 60)

    def test_non_resolution_failure_neither_waits_nor_retries(self):
        pauses = []
        run = Mock(return_value=self.result(1, '> Task :app:compileDebugKotlin FAILED\n'))
        self.assertEqual(1, target.warm(run, pauses.append, Mock()))
        self.assertEqual(1, run.call_count)
        self.assertEqual([], pauses)

    def test_probe_is_bounded_head_only_and_does_not_read_content(self):
        opener = MagicMock()
        opener.open.return_value.__enter__.return_value.status = 200
        target.central_probe(VERSION, opener)
        self.assertEqual(6, opener.open.call_count)
        for call in opener.open.call_args_list:
            request = call.args[0]
            self.assertEqual('HEAD', request.get_method())
            self.assertIn(request.host, ('maven-central.storage-download.googleapis.com', 'repo.maven.apache.org', 'repo1.maven.org'))
            self.assertIn('/maven2/com/google/devtools/ksp/', request.full_url)
            self.assertEqual(5, call.kwargs['timeout'])
        opener.open.return_value.__enter__.return_value.read.assert_not_called()

    def test_probe_network_error_redacts_message_and_returns(self):
        import contextlib
        import io
        opener = MagicMock()
        opener.open.side_effect = OSError('SYNTHETIC_PRIVATE_ERROR_MUST_NOT_PRINT')
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            target.central_probe(VERSION, opener)
        self.assertEqual(6, opener.open.call_count)
        self.assertNotIn('SYNTHETIC_PRIVATE', output.getvalue())
        self.assertEqual(6, output.getvalue().count('network-unavailable'))
        opener.reset_mock()
        target.central_probe('bad/version', opener)
        opener.open.assert_not_called()

    def test_http_protocol_failure_never_prints_server_text(self):
        import contextlib
        import http.client
        import io
        for error in [http.client.BadStatusLine('SYNTHETIC_PRIVATE_SERVER_TEXT'),
                      http.client.IncompleteRead(b'SYNTHETIC_PRIVATE_BODY'),
                      http.client.RemoteDisconnected('SYNTHETIC_PRIVATE_REASON')]:
            with self.subTest(error=type(error).__name__):
                opener = MagicMock()
                opener.open.side_effect = error
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    target.central_probe(VERSION, opener)
                self.assertNotIn('SYNTHETIC_PRIVATE', output.getvalue())
                self.assertEqual(6, output.getvalue().count('network-unavailable'))

    def test_http_error_is_closed_without_reading_body(self):
        import contextlib
        import io
        import urllib.error
        body = MagicMock()
        error = urllib.error.HTTPError('https://synthetic.invalid', 404, 'private reason', {}, body)
        opener = MagicMock()
        opener.open.side_effect = error
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            target.central_probe(VERSION, opener)
        body.read.assert_not_called()
        self.assertTrue(body.close.called)
        self.assertNotIn('private reason', output.getvalue())
        self.assertEqual(6, output.getvalue().count(': 404.'))

    def test_success_once_help_only(self):
        run = Mock(return_value=self.result(0, 'BUILD SUCCESSFUL'))
        pause = Mock()
        self.assertEqual(target.warm(run, pause, Mock()), 0)
        self.assertEqual(run.call_count, 1)
        self.assertEqual(run.call_args.args[0], ['sh', 'gradlew', '--no-daemon', 'help'])
        pause.assert_not_called()

    def test_exact_resolution_retries_bounded_and_returns_failure(self):
        run = Mock(return_value=self.result(1, RESOLUTION))
        pause = Mock()
        self.assertEqual(target.warm(run, pause, Mock()), 1)
        self.assertEqual(run.call_count, 5)
        commands = [c.args[0] for c in run.call_args_list]
        self.assertNotIn('--refresh-dependencies', commands[0])
        self.assertTrue(all('--refresh-dependencies' in c for c in commands[1:]))
        self.assertTrue(all(c[-1] == 'help' for c in commands))
        self.assertEqual([c.args[0] for c in pause.call_args_list], [10, 30, 60, 120])
        self.assertNotIn('--info', commands[0])
        self.assertTrue(all('--info' not in c for c in commands[1:4]))
        self.assertIn('--info', commands[4])

    def test_resolution_then_success(self):
        run = Mock(side_effect=[self.result(1, RESOLUTION), self.result(0, 'ok')])
        self.assertEqual(target.warm(run, Mock(), Mock()), 0)
        self.assertEqual(run.call_count, 2)

    def test_compile_test_other_plugin_and_wrong_version_never_retry(self):
        for text in [RESOLUTION + '\n> Task :app:testDebugUnitTest FAILED',
                     RESOLUTION + '\n> Task :app:compileDebugKotlin FAILED',
                     RESOLUTION.replace(VERSION, '9.9.9'),
                     RESOLUTION.replace('com.google.devtools.ksp', 'another.plugin'),
                     'FAILURE: assertion failed', 'Network timeout']:
            with self.subTest(text=text):
                run = Mock(return_value=self.result(7, text))
                pause = Mock()
                self.assertEqual(target.warm(run, pause, Mock()), 7)
                self.assertEqual(run.call_count, 1)
                pause.assert_not_called()

    def test_timeout_not_retried(self):
        run = Mock(side_effect=subprocess.TimeoutExpired('gradle', 180))
        with self.assertRaises(subprocess.TimeoutExpired):
            target.warm(run, Mock(), Mock())
        self.assertEqual(run.call_count, 1)

    def test_budget_stops_before_fifth_attempt_and_probes_once(self):
        import contextlib
        import io
        now = [0]
        def fake_run(*args, **kwargs):
            now[0] += 180
            return self.result(1, RESOLUTION)
        pauses = []
        def fake_pause(seconds):
            pauses.append(seconds)
            now[0] += seconds
        run = Mock(side_effect=fake_run)
        probe = Mock()
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            rc = target.warm(run, fake_pause, probe, clock=lambda: now[0], budget=1000)
        self.assertEqual(rc, 1)
        self.assertEqual(run.call_count, 4)
        self.assertLess(run.call_count, 5)
        self.assertEqual(pauses, [10, 30, 60])
        probe.assert_called_once_with(VERSION)
        self.assertIn('Warm budget 1000s would be exceeded; no further retry.', output.getvalue())

    def test_default_budget_quick_success_returns_zero(self):
        self.assertEqual(target.WARM_BUDGET_SECONDS, 1200)
        now = [0]
        run = Mock(return_value=self.result(0, 'BUILD SUCCESSFUL'))
        pause = Mock()
        probe = Mock()
        self.assertEqual(target.warm(run, pause, probe, clock=lambda: now[0]), 0)
        self.assertEqual(run.call_count, 1)
        pause.assert_not_called()
        probe.assert_not_called()


if __name__ == '__main__':
    unittest.main()
