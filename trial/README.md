# M0 engine login-only diagnostic

The manually dispatched `m0-engine-trial.yml` workflow runs only from `main`.
It offers one phase, `login-only`, and makes no municipal case writes. The
`EngineLiveTrialTest` runs on the JVM. The diagnostic tries direct egress first;
its VPN fallback runs only after a proven egress block. The workflow requires a
`LOGIN_OK` marker and always cleans up the tunnel and temporary files.

The owner retired the manual submit phase, live-emulator filing lane and trial
data rotation on 2026-12-15. Use the separately approved batch workflow for
filing. The login diagnostic does not accept filing approvals or report data.
The existing VPN helper remains in `trial/` for the batch workflow.

This change removes two legacy ciphertext files and their pin from the current
tree. It does not erase them from Git history or change key handling. Any
historical data or key disposition is a separate security decision.
