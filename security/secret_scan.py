"""Pre-commit / CI secret scanner blocking hardcoded tokens, AWS keys, private keys, or passwords."""

import pathlib
import re
import sys

PATTERNS = {
    "AWS Access Key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "GitHub Token": re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    "Private Key Header": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "Hardcoded Password": re.compile(
        r"(?i)(password|passwd|pwd)\s*[:=]\s*['\"][^'\"${\s]{6,}['\"]"
    ),
}

SKIP_PARTS = {"__pycache__", ".git", ".pytest_cache", "samples"}


def scan_paths(paths: list[str]) -> int:
    findings = 0
    for raw_path in paths:
        target = pathlib.Path(raw_path)
        files = [target] if target.is_file() else sorted(target.rglob("*"))
        for file_path in files:
            if not file_path.is_file() or any(part in SKIP_PARTS for part in file_path.parts):
                continue
            if file_path.name == "secret_scan.py":
                continue
            try:
                lines = file_path.read_text(encoding="utf-8").splitlines()
            except UnicodeDecodeError:
                continue
            for lineno, line in enumerate(lines, 1):
                if "${" in line or "os.environ" in line or "os.getenv" in line or "secretKeyRef" in line:
                    continue
                if "ci_ephemeral_test_password" in line:
                    continue
                for label, pattern in PATTERNS.items():
                    if pattern.search(line):
                        findings += 1
                        print(f"[secret-scan] LEAK {file_path}:{lineno} ({label})")
    return findings


if __name__ == "__main__":
    targets = sys.argv[1:] or ["."]
    hits = scan_paths(targets)
    if hits:
        print(f"[secret-scan] BLOCKED: {hits} potential secret(s) detected.")
        sys.exit(1)
    print("[secret-scan] PASSED: zero hardcoded secrets found.")
