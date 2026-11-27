# Proposed login diagnostic activation boundary

This change is PREPARATION ONLY. The workflow remains hard-disabled. Nothing provisions an environment, copies a secret, approves a deployment, creates a tunnel, or calls the municipality.

## Recommended credential boundary

Use a dedicated `city-login-diagnostic` environment, restricted to main with required reviewer protection retained. Inject only seven uniquely named `LOGIN_DIAG_*` secrets: municipal subscription key, app username/password, and the four existing VPN fields. The workflow no longer references the inherited production secret names. Missing dedicated secrets must stop, never fall back. No reporter identity, photos, case identifiers, archive token or custody key is requested or injected.

The municipal credentials may still have write capability. A caller that performs Login only does not make those credentials read-only. No vendor-scoped diagnostic credential has been verified. Do not make that claim or create a new credential without separate authority. Repository-level secrets still exist and remain available to other repository code: this proposal limits this workflow's explicit injection, not the entire repository's credential reach. No repository secret migration is proposed.

## Before a later activation

1. Independently review this exact tree and the existing production client/transport closure. Complete normal required technical CI. Keep hard-disabled until qualification is complete.
2. Decide whether the existing API credentials may be duplicated under the seven diagnostic names for Login-only execution, or use verified vendor-scoped credentials if available. This proposal does not perform that duplication or change environment/reviewer policy.
3. Verify actual dedicated environment protection, main-only deployment policy and secret metadata through the live service. An environment label in YAML is not evidence that protection exists. Do not allow implicit unprotected environment creation.
4. Make any later enabling change its own reviewed exact-head change. Keep repository/owner/main/first-attempt, immutable source SHA and a maximum 30-minute UTC admission window. The admission script runs before private injection. Expiry is checked before setup; the existing 20-minute job timeout bounds later execution, not a promise that the login happens before the admission timestamp.
5. Review transport reproducibility: Ubuntu apt packages remain unpinned; the 20-minute job budget has not been measured. Accept or fix this explicitly during activation review. Do not claim synthetic tests prove runner firewall behavior. Preserve ppp42 IPv4 HTTPS enforcement, IPv6 refusal, route recheck, no direct fallback and unconditional cleanup.
6. Only after those gates, perform one explicitly scoped diagnostic attempt and inspect the fixed outcome marker. Never rerun an uncertain attempt automatically. Login success proves only current authentication over that network. It does not prove CreateCase, AddFile or readiness to file a particular report.

Existing owner instructions allow API read tests without another routine approval and require approval before a real submission. This plan does not reinterpret that as a ban on read tests. The unresolved operational decision is permission for any new credential/environment provisioning and the deliberately disabled activation boundary, not ordinary Login-test permission. Real case/contact/photo work remains outside this diagnostic.

## Tests

Synthetic admission tests cover each missing/changed identity boundary, source mismatch and expiry bounds. Existing transport tests retain the hard-disabled assertion and cleanup/no-write checks. Existing Kotlin fake-client/MockWebServer tests remain unchanged. No live municipality test is part of this preparation.
