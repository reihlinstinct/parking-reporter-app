"""Check the documentation-stage foundation, not app correctness or all secrets."""

from pathlib import Path
import re
import hashlib
import sys
import subprocess
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = (
    "README.md", "CHANGELOG.md", "SECURITY.md", "CONTRIBUTING.md", "docs/DESIGN.md",
    "docs/RELEASE_CHECKLIST.md", ".gitignore", ".editorconfig",
    ".github/PULL_REQUEST_TEMPLATE.md", ".github/ISSUE_TEMPLATE/bug_report.md",
    ".github/ISSUE_TEMPLATE/feature_request.md",
    ".github/workflows/repository-checks.yml",
)


def trial_job_pinned(source: str) -> bool:
    # Deliberately strict shape: activation must update this invariant in review.
    lines = source.splitlines()
    try:
        start = lines.index('  trial:') + 1
    except ValueError:
        return False
    job = []
    for line in lines[start:]:
        if re.match(r'^  [A-Za-z_][\w-]*:', line):
            break
        job.append(line)
    gates = [line for line in job if re.match(r'^    if:', line)]
    import json
    config = json.loads((ROOT / 'scripts/supervised_trial_activation.json').read_text())
    expected = "    if: ${{ github.ref == 'refs/heads/main' && inputs.confirm == 'GPS_ONLY_ONCE' && inputs.private_data_commit == '" + config['privateCommit'] + "' && inputs.batch_path == '" + config['batchPath'] + "' && inputs.approved_outer_sha256 == '" + config['outerSha256'] + "' }}"
    # The reviewed execution-mirror isolation adds an exact original-repository
    # conjunction, while retaining every immutable one-time activation pin.
    original_only = "github.repository == 'reihlinstinct/parking-reporter-app' && github.repository_id == '1411863751'"
    pinned = expected.strip().removeprefix('if: ${{ ').removesuffix(' }}')
    guarded = '    if: ' + json.dumps('${{ (' + original_only + ') && (' + pinned + ') }}')
    return gates == [guarded]


def check() -> list[str]:
    errors: list[str] = []
    trial = ROOT / '.github/workflows/supervised-api-trial.yml'
    if not trial.is_file() or not trial_job_pinned(trial.read_text(encoding='utf-8')):
        errors.append('Supervised API trial must remain pinned to the one reviewed encrypted package')
    for relative in REQUIRED:
        path = ROOT / relative
        if not path.is_file() or not path.read_text(encoding="utf-8").strip():
            errors.append(f"Missing or empty required file: {relative}")
    for path in ROOT.rglob("*.md"):
        if ".git" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)]+)\)", text):
            if ":" in target or target.startswith("#"):
                continue
            local = target.split("#", 1)[0]
            if local and not (path.parent / local).exists():
                # Pages under docs/wiki/ are GitHub Wiki source: they use
                # extensionless page-name links ([x](Home)) that resolve to
                # <name>.md here and to the wiki page after sync.
                if path.relative_to(ROOT).parts[:2] == ("docs", "wiki") and (
                    path.parent / f"{local}.md"
                ).is_file():
                    continue
                errors.append(f"Broken local link in {path.relative_to(ROOT)}: {target}")
    gradle = ROOT / "app" / "build.gradle.kts"
    changelog = ROOT / "CHANGELOG.md"
    if gradle.is_file() and changelog.is_file():
        match = re.search(r'versionName\s*=\s*"([^"]+)"', gradle.read_text(encoding="utf-8"))
        if match:
            base = match.group(1).split("-", 1)[0]
            if f"## [{base}]" not in changelog.read_text(encoding="utf-8"):
                errors.append(f"CHANGELOG.md missing entry for version {base}")
    release_workflow = ROOT / ".github" / "workflows" / "release.yml"
    if release_workflow.is_file():
        workflow_text = release_workflow.read_text(encoding="utf-8")
        if (
            re.search(r"(?m)^\s*contents:\s*write\s*$", workflow_text)
            or re.search(r"\b(?:git\s+(?:push|tag)|gh\s+release\s+create)\b", workflow_text)
            or "RELEASE_PAT" in workflow_text
            or "version.patch" not in workflow_text
            or "source_commit=%s" not in workflow_text
        ):
            errors.append("release.yml must only prepare a pinned candidate; do not give it repository or release writes")
    readme = (ROOT / "README.md").read_text(encoding="utf-8") if (ROOT / "README.md").exists() else ""
    for milestone in range(7):
        if f"M{milestone}" not in readme:
            errors.append(f"README missing M{milestone}")
    for path in ROOT.rglob("*"):
        if not path.is_file() or ".git" in path.parts:
            continue
        if path.suffix.lower() in {".jks", ".keystore", ".p12", ".apk", ".aab", ".db"} or path.name == ".env":
            errors.append(f"Forbidden sensitive/generated file: {path.relative_to(ROOT)}")
    wrapper = ROOT / "gradle/wrapper/gradle-wrapper.jar"
    expected_wrapper = "621008afc4f5d59357fcf06ffa644dd5aade5e091bdc363742710445f73cdaf8"
    prepare_wrapper = (ROOT / "scripts/prepare_wrapper.sh").read_text(encoding="utf-8")
    # Pin the runtime assignment and make sure the wrapper digest is compared
    # to it before the OCR preparation step, not merely mentioned in a comment.
    shell_pins = re.findall(r"(?m)^sha=([a-f0-9]{64})$", prepare_wrapper)
    wrapper_comparison = re.search(
        r'(?m)^file=gradle/wrapper/gradle-wrapper\.jar$[\s\S]*?'
        r'^actual=\$\(sha256sum < "\$file"\)\n'
        r'^actual=\$\{actual%% \*\}\n'
        r'^if \[ "\$actual" != "\$sha" \]; then\n[^\n]+\n'
        r'^  rm -f "\$file"\n^  exit 1\n^fi\n\n^sh scripts/prepare_ocr_model\.sh$',
        prepare_wrapper,
    )
    if shell_pins != [expected_wrapper] or not wrapper_comparison:
        errors.append("prepare_wrapper.sh must enforce the same wrapper SHA256 pin as check_repository.py")
    if not wrapper.is_file() or hashlib.sha256(wrapper.read_bytes()).hexdigest() != expected_wrapper:
        errors.append("Gradle wrapper JAR must match the pinned upstream SHA256")
    # Launcher resources are an app identity, not the Quick Settings tile.
    manifest = ROOT / "app/src/main/AndroidManifest.xml"
    android = "{http://schemas.android.com/apk/res/android}"
    if manifest.is_file():
        application = ET.parse(manifest).getroot().find("application")
        for attr, name in (("icon", "ic_launcher"), ("roundIcon", "ic_launcher_round")):
            if application is None or application.get(android + attr) != "@mipmap/" + name:
                errors.append("Application must declare launcher " + attr)
            icon = ROOT / f"app/src/main/res/mipmap-anydpi-v26/{name}.xml"
            if not icon.is_file():
                errors.append("Missing adaptive launcher icon: " + name)
                continue
            adaptive = ET.parse(icon).getroot()
            for layer in ("background", "foreground", "monochrome"):
                node = adaptive.find(layer)
                resource = node.get(android + "drawable", "") if node is not None else ""
                if not resource.startswith("@drawable/") or not (
                    ROOT / "app/src/main/res/drawable" / (resource.removeprefix("@drawable/") + ".xml")
                ).is_file():
                    errors.append(f"Launcher {name} needs a valid {layer} resource")
    # The recorded live flow must use the shipped palette, not M3 baseline purple.
    live_test = ROOT / "app/src/androidTest/java/io/github/reihlinstinct/reporter/live/LiveEmulatorSubmissionTest.kt"
    if live_test.is_file():
        live_source = live_test.read_text(encoding="utf-8")
        if ("import io.github.reihlinstinct.reporter.ui.theme.AppTheme" not in live_source
                or not re.search(r"compose\.setContent\s*\{\s*AppTheme\s*\{", live_source)
                or re.search(r"\bMaterialTheme\s*\{", live_source)):
            errors.append("Live emulator flow must render with AppTheme, never baseline MaterialTheme")
    # The existing scaffold CI invokes this checker. Keep icon geometry tests
    # in that path without adding a workflow or third-party dependency.
    icon_tests = subprocess.run([sys.executable, str(ROOT / "tests/test_launcher_geometry.py")],
        capture_output=True, text=True)
    if icon_tests.returncode:
        errors.append("Launcher geometry regression failed: " + icon_tests.stderr)
    return errors


if __name__ == "__main__":
    failures = check()
    for failure in failures:
        print(failure, file=sys.stderr)
    if failures:
        sys.exit(1)
    print("Scaffolding checks passed. This script does not prove Android build/unit/e2e results.")
