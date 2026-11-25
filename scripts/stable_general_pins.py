BASELINE = '6f4fa5b18073807a20b4c829deb1e98ddf19602d'
BRANCH = 'submission/stable-general-adapter-20261125'
META = {'scripts/test_stable_general_recovery.py', 'scripts/stable_general_pins.py', 'scripts/stable_general_recovery.py'}
BLOBS = {
    '.github/workflows/approved-case-batch.yml':
        'e05030d6f9f4d130f4d9cf469e622d7b73fece4b',
    '.github/workflows/gitleaks.yml':
        '2d394ce6150557e8e8bbba06a33b5f1c22ce96d7',
    'scripts/ci/install_gitleaks.sh':
        '1f3d717a12189d2e29bf76f4d863e39cd2fbb3d1',
    'scripts/ci/scan_gitleaks_history.sh':
        '53ceed8f01c689fd043e3568f4f75d92b8e2b14c',
    'scripts/test_gitleaks_history.py':
        '437b08f80cf50e076431e6dca19f78b4347101b5',
    '.gitleaksignore':
        '42404179a95615e2812ff32939b9fa1abb43ae1d',
}
