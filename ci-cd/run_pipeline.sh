#!/usr/bin/env bash
# Local CI/CD quality & security gate runner mirroring .github/workflows/pipeline.yml
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

run_gate() {
    local title="$1"
    shift
    echo
    echo "===== ${title} ====="
    if "$@"; then
        echo "PASSED: ${title}"
    else
        echo "FAILED: ${title} -> pipeline stopped!" >&2
        exit 1
    fi
}

export SKIP_APP_AUTOCREATE=1

run_gate "Gate 1a: Lint (flake8)" python3 -m flake8 app --max-line-length=120
run_gate "Gate 1b: Unit tests + coverage >= 85%" python3 -m pytest app/tests/test_unit.py -v --cov=app --cov-fail-under=85
run_gate "Gate 2a: Secret scanner" python3 security/secret_scan.py app docker k8s infra gitops security observability dr
run_gate "Gate 2b: SAST (Bandit)" python3 -m bandit -r app -ll
run_gate "Gate 2c: Dependency CVEs (pip-audit)" python3 -m pip_audit -r app/requirements.txt --strict
run_gate "Gate 3: Integration tests" python3 -m pytest app/tests/test_integration.py -v

echo
echo "All local CI/CD gates PASSED!"
