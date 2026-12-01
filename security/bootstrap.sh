#!/usr/bin/env bash
# Idempotent OpenBao/Vault bootstrap: audit log, KV v2 engine, random DB secret, AppRole
set -euo pipefail

export VAULT_ADDR="${VAULT_ADDR:-http://127.0.0.1:8200}"
VAULT_BIN="${VAULT_BIN:-bao}"

echo "[vault] Checking initialization status at ${VAULT_ADDR}..."
if ! "$VAULT_BIN" status >/dev/null 2>&1; then
    echo "[vault] Ensure OpenBao/Vault is running and unsealed (3-of-5 Shamir keys)." >&2
    exit 1
fi

"$VAULT_BIN" audit enable file file_path=./vault-audit.log >/dev/null 2>&1 || true
"$VAULT_BIN" secrets enable -path=secret kv-v2 >/dev/null 2>&1 || true
"$VAULT_BIN" auth enable approle >/dev/null 2>&1 || true

# Generate a strong 32-character database password inside runtime memory (never saved to Git)
DB_PASS=$(python3 -c "import secrets, string; alphabet=string.ascii_letters+string.digits; print(''.join(secrets.choice(alphabet) for _ in range(32)))")
"$VAULT_BIN" kv put secret/taskapi/db username="taskapi" password="${DB_PASS}" >/dev/null
unset DB_PASS

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
"$VAULT_BIN" policy write deployer "${SCRIPT_DIR}/deployer-policy.hcl"
"$VAULT_BIN" write auth/approle/role/capstone-deployer \
    token_policies="deployer" \
    token_ttl="10m" \
    token_max_ttl="20m" \
    secret_id_ttl="30m" \
    secret_id_num_uses=1

echo "[vault] Bootstrap complete (KV v2 + AppRole 'capstone-deployer' + file audit enabled)."
