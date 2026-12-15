# M0 engine-level live trial (owner-approved 2026-11-09)

One owner-approved trial of the app's municipal submission engine from
GitHub Actions. Design:

- **Engine-level**: `EngineLiveTrialTest` drives the app's real classes
  (`SubmissionCoordinator`, `SubmissionStateMachine`, `OkHttpMunicipalClient`,
  `StreetDirectory`) on the JVM. No emulator, no screens.
- **Phase**: `login-only` (workflow_dispatch input) - diagnostic Login call
  only. No case writes. The `submit` phase, the live-emulator E2E lane and the
  trial-data rotation workflow were retired 2026-12-15 (owner decision): the
  approved-case-batch route is the standing filing path.
- **Transport**: login-only retains its diagnostic direct-first behavior.
  Real submit is VPN-first: validate mandatory inputs, bring up the owner's
  L2TP/IPsec tunnel once, verify every municipal IPv4 route uses PPP, then
  invoke the municipal engine once. A missing secret or tunnel/route failure
  stops before LOGIN. No direct-submit fallback or case retry is allowed.
  HTTPS cannot bypass PPP and IPv6 HTTPS is rejected. PPP destinations in
  private/local/shared address ranges are blocked, so the tunnel is an
  internet exit rather than access to home-network devices.
- **Guards**: manual dispatch on the canonical repository's main branch only,
  protected environment, exact approved text hash, existing engine checkpoint,
  duplicate-photo/unknown-outcome safeguards, concurrency, and always-cleanup.
  The private filing reservation must be reconciled before each dispatch;
  an uncertain prior municipal write is never grounds for another attempt.
  Public CI still requires trusted, reviewed code: secrets masking does not
  protect against malicious workflow/dependency code. Do not add PR/fork secret
  jobs. Keep all report data out of source, output and artifacts.
- **Privacy**: diagnostic specifics live only in Actions secrets and are
  passed as env. The legacy encrypted trial inputs were removed with the
  retired lanes; nothing report-specific is printed.
- The workflow refuses to run from any ref except `main`.
- `TRIAL_SUBJECT` must name a supported app category (for example
  `sidewalk_parking` or `bollard_request`). There is no default: a missing or
  unknown category blocks the run. `TRIAL_PLATE` may be absent only for a
  plate-free category; normal draft validation still applies.
- Adding a category does not authorize a filing or bypass the environment
  approval gate. Every real submit still needs its exact approved text hash.

The remaining `trial/` content is the login-only diagnostic plus the VPN
helper used by the approved batch route.

Note: the encrypted photo blob stays in this repo's git history even after
trial/ is removed; the TRIAL_DATA_KEY's secrecy is the only protection, so
the key must never leave the secrets store.

## VPN-first submit sequence

```mermaid
flowchart TD
  A[Manual main dispatch and protected environment] --> B[Validate exact approval hash and mandatory inputs]
  B --> C[One owner tunnel attempt]
  C --> D[Kill-switch, LAN isolation and municipal route check]
  D --> E[Decrypt input in temporary storage]
  E --> F[Existing engine, one municipal attempt]
  F --> G[Fixed safe result markers]
  G --> H[Always remove tunnel and plaintext]
  C -->|failure| H
  D -->|failure| H
  F -->|unknown write outcome| H
```

No edge returns from a municipal result to submission. An unknown outcome
requires private reconciliation, never automatic retry. The tunnel's secret
values and raw negotiation output must not be printed or uploaded.
