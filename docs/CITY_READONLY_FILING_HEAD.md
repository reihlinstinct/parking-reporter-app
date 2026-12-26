# Read-only city readiness at the filing head

The existing `city-readonly-checks` environment still controls the owner-only, main-only job. An empty `stable_sha` checks the current main probe. To check the frozen filing probe instead, supply the exact reviewed SHA `eac484968784bdac59d0e049b5b30f05a496c5d2` and leave `catalog_diagnostic` off. The workflow checks the protected `submission/stable-main-20261217` branch and the fetched commit against that SHA. The old `Stable` tag is not the filing branch and is not moved by this workflow.

The job reads only the frozen probe file from that commit. It keeps the main checkout, checks that the frozen and main dependency lock files match, and uses the same pinned helper archive as the frozen workflow. The frozen probe compares against its own expected catalog. A successful login followed by a fingerprint mismatch is a catalog failure, even if the standard main probe passes with its newer baseline. Neither probe proves filing or photo attachment, and neither creates, amends, or lists cases.

When the filing branch changes, review the new branch and SHA, the frozen probe, and its helper and dependency pins together in a normal PR. Do not accept a runtime-supplied branch name, replace a mismatched fingerprint, or change the protected workflow environment to make this check pass.
