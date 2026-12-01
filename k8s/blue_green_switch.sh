#!/usr/bin/env bash
# Atomic Blue-Green Service selector switch for taskapi-public with smoke test gate
set -euo pipefail

TARGET_TRACK="${1:?Usage: $0 <stable|canary>}"
NAMESPACE="taskapi"

if [[ "$TARGET_TRACK" != "stable" && "$TARGET_TRACK" != "canary" ]]; then
    echo "Target track must be 'stable' or 'canary'" >&2
    exit 1
fi

echo "[blue-green] Smoke testing taskapi-${TARGET_TRACK}..."
kubectl -n "$NAMESPACE" run smoke-probe --rm -i --restart=Never --image=curlimages/curl:8.10.1 -- \
    curl -sf "http://taskapi-${TARGET_TRACK}.${NAMESPACE}.svc.cluster.local/readyz"

echo "[blue-green] Switching taskapi-public selector to track=${TARGET_TRACK}..."
kubectl -n "$NAMESPACE" patch service taskapi-public \
    -p "{\"spec\":{\"selector\":{\"app\":\"taskapi\",\"track\":\"${TARGET_TRACK}\"}}}"
echo "[blue-green] Traffic switched atomically to track=${TARGET_TRACK}"
