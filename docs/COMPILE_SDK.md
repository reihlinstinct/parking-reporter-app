# Compile SDK 37.1

Compose BOM 2026.11.01 selects Compose 1.13 artifacts whose AAR metadata requires compileSdk 37.1. Use the AGP expanded compileSdk block with release(37) and minorApiLevel = 1. An integer compileSdk = 37 selects 37.0 and does not meet that requirement.

This is a compile-time requirement, not a runtime target change. targetSdk remains 37 and minSdk remains 26. The API 29/30/36 emulator matrix stays unchanged. Do not replace runtime image API levels with the compile platform version.

AGP may install the 37.1 SDK platform during normal builds. Local or offline installations need the platform package `platforms;android-37.1` before Gradle runs. The offline source regression checks only configuration intent. Actual lint, build, unit tests and emulator tests are separate CI acceptance, not implied by that regression.

Reference: https://developer.android.com/build

Tasks:
- [x] Set explicit minor compile SDK without changing runtime bounds.
- [x] Add offline regression checks for the minor-level and runtime bounds.
- [ ] Complete exact-head Android build, lint and device CI.
- [ ] Obtain independent full-source review of this SDK patch.
