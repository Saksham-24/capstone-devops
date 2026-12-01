"""GitOps pull-based reconciliation loop keeping cluster state synced to Git."""

import argparse
import subprocess
import sys
import time


def run(cmd: list[str], capture: bool = False) -> str:
    res = subprocess.run(cmd, capture_output=capture, text=True, check=True)
    return res.stdout.strip() if capture else ""


def sync_once(repo_dir: str, branch: str, last_sha: str | None) -> str:
    run(["git", "-C", repo_dir, "fetch", "origin", branch, "--quiet"])
    run(["git", "-C", repo_dir, "checkout", branch, "--quiet"])
    run(["git", "-C", repo_dir, "pull", "--ff-only", "origin", branch, "--quiet"])

    sha = run(["git", "-C", repo_dir, "rev-parse", "--short", "HEAD"], capture=True)
    msg = run(["git", "-C", repo_dir, "log", "-1", "--pretty=%s"], capture=True)

    if sha != last_sha:
        print(f"[gitops] detected new commit {sha}: {msg}", flush=True)
    else:
        print(f"[gitops] drift-check sync at commit {sha}", flush=True)

    run(["kubectl", "apply", "-k", f"{repo_dir}/gitops"])
    run(["kubectl", "-n", "taskapi", "rollout", "status", "deployment/taskapi-stable", "--timeout=90s"])
    return sha


def main() -> int:
    parser = argparse.ArgumentParser(description="Pull-based GitOps reconciler")
    parser.add_argument("--repo-dir", default=".", help="Path to local Git checkout")
    parser.add_argument("--branch", default="main")
    parser.add_argument("--interval", type=int, default=15)
    parser.add_argument("--once", action="store_true", help="Run a single reconciliation pass and exit")
    args = parser.parse_args()

    last_sha: str | None = None
    while True:
        last_sha = sync_once(args.repo_dir, args.branch, last_sha)
        if args.once:
            return 0
        time.sleep(args.interval)


if __name__ == "__main__":
    sys.exit(main())
