"""Health-check failover controller: polls primary /readyz and promotes standby after 3 failures."""

import argparse
import json
import sys
import time
import urllib.request


def probe(url: str) -> dict | None:
    try:
        with urllib.request.urlopen(url, timeout=1.5) as resp:
            if resp.status == 200:
                return json.loads(resp.read())
    except Exception:
        return None
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Primary/Standby health-check failover")
    parser.add_argument("--primary", default="http://127.0.0.1:8001/readyz")
    parser.add_argument("--standby", default="http://127.0.0.1:8002/readyz")
    parser.add_argument("--threshold", type=int, default=3)
    parser.add_argument("--interval", type=float, default=0.5)
    parser.add_argument("--ticks", type=int, default=12)
    args = parser.parse_args()

    nodes = [("PRIMARY", args.primary), ("STANDBY", args.standby)]
    active = 0
    fails = 0
    t_fail: float | None = None

    for _ in range(args.ticks):
        name, url = nodes[active]
        res = probe(url)
        ts = time.strftime("%H:%M:%S")
        if res is not None:
            fails = 0
            print(f"{ts} [lb] traffic -> {name}: {res}")
            if t_fail is not None:
                print(f"{ts} [lb] FAILOVER COMPLETE in {time.time() - t_fail:.2f}s")
                t_fail = None
        else:
            fails += 1
            t_fail = t_fail or time.time()
            print(f"{ts} [lb] health check FAILED on {name} ({fails}/{args.threshold})")
            if fails >= args.threshold and active == 0:
                active = 1
                fails = 0
                print(f"{ts} [lb] *** promoting STANDBY to active ***")
                continue
        time.sleep(args.interval)
    return 0


if __name__ == "__main__":
    sys.exit(main())
