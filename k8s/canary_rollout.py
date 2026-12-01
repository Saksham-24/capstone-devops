"""Progressive Canary Rollout Controller (10% -> 30% -> 60% -> Promote) driven by Prometheus SLOs."""

import argparse
import json
import subprocess
import sys
import time
import urllib.parse
import urllib.request

STEPS = [10, 30, 60]
MAX_ERR_RATIO = 0.02       # 2.0% absolute error ratio ceiling
MAX_ERR_DELTA = 0.01       # +1.0 percentage point worse than stable
MAX_P95_MS = 250.0         # 250 ms P95 SLO
MAX_P95_RATIO = 2.0        # canary p95 <= 2x stable p95


def kubectl(*args: str) -> str:
    res = subprocess.run(["kubectl", *args], capture_output=True, text=True, check=True)
    return res.stdout.strip()


def prom_query(prom_url: str, query: str) -> dict[str, float]:
    url = f"{prom_url.rstrip('/')}/api/v1/query?query={urllib.parse.quote(query)}"
    with urllib.request.urlopen(url, timeout=5) as resp:
        payload = json.loads(resp.read())
    out = {}
    for item in payload.get("data", {}).get("result", []):
        track = item["metric"].get("track", "unknown")
        val = float(item["value"][1])
        out[track] = val
    return out


def set_weights(stable_weight: int, canary_weight: int) -> None:
    patch = json.dumps(
        {
            "spec": {
                "weighted": {
                    "services": [
                        {"name": "taskapi-stable", "port": 80, "weight": stable_weight},
                        {"name": "taskapi-canary", "port": 80, "weight": canary_weight},
                    ]
                }
            }
        }
    )
    kubectl("-n", "taskapi", "patch", "traefikservice", "taskapi-weighted", "--type=merge", "-p", patch)


def rollback() -> None:
    set_weights(100, 0)
    kubectl("-n", "taskapi", "scale", "deployment/taskapi-canary", "--replicas=0")


def main() -> int:
    parser = argparse.ArgumentParser(description="Automated Canary Rollout Controller")
    parser.add_argument("--image", required=True, help="Container image for canary")
    parser.add_argument("--version", required=True, help="APP_VERSION label for canary")
    parser.add_argument("--prometheus-url", default="http://127.0.0.1:9090")
    parser.add_argument("--step-seconds", type=int, default=30)
    args = parser.parse_args()

    print(f"Deploying canary {args.version} ({args.image}) with 1 replica, 0% traffic")
    kubectl("-n", "taskapi", "set", "image", "deployment/taskapi-canary", f"taskapi={args.image}")
    kubectl("-n", "taskapi", "set", "env", "deployment/taskapi-canary", f"APP_VERSION={args.version}")
    kubectl("-n", "taskapi", "scale", "deployment/taskapi-canary", "--replicas=1")
    kubectl("-n", "taskapi", "rollout", "status", "deployment/taskapi-canary", "--timeout=90s")

    for pct in STEPS:
        set_weights(100 - pct, pct)
        time.sleep(args.step_seconds)

        err_map = prom_query(args.prometheus_url, "taskapi:error_ratio:rate1m")
        lat_map = prom_query(args.prometheus_url, "taskapi:latency_p95:rate1m")

        c_err = err_map.get("canary", 0.0)
        s_err = err_map.get("stable", 0.0)
        c_lat = lat_map.get("canary", 0.0) * 1000.0
        s_lat = lat_map.get("stable", 0.0) * 1000.0

        reasons = []
        if c_err > MAX_ERR_RATIO:
            reasons.append(f"canary error ratio {c_err * 100:.1f}% > {MAX_ERR_RATIO * 100:.0f}%")
        if c_err - s_err > MAX_ERR_DELTA:
            reasons.append(f"canary errors +{(c_err - s_err) * 100:.1f}pp vs stable")
        if c_lat > MAX_P95_MS:
            reasons.append(f"canary p95 {c_lat:.1f}ms > {MAX_P95_MS:.0f}ms")
        if s_lat > 0 and c_lat > MAX_P95_RATIO * s_lat:
            reasons.append(f"canary p95 {c_lat / s_lat:.1f}x stable")

        if reasons:
            rollback()
            print(f"{pct}% | ROLLBACK: {'; '.join(reasons)}")
            return 1
        print(f"{pct}% | PASS (canary err={c_err * 100:.2f}%, p95={c_lat:.1f}ms)")

    print(f"Promoting {args.image} to taskapi-stable (maxUnavailable=0)...")
    kubectl("-n", "taskapi", "set", "image", "deployment/taskapi-stable", f"taskapi={args.image}")
    kubectl("-n", "taskapi", "set", "env", "deployment/taskapi-stable", f"APP_VERSION={args.version}")
    kubectl("-n", "taskapi", "rollout", "status", "deployment/taskapi-stable", "--timeout=120s")
    rollback()
    print("PROMOTED: stable updated and canary scaled to 0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
