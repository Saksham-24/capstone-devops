"""Fetch Task API DB credentials from OpenBao/Vault via AppRole with log masking and token revocation."""

import os
import sys

import hvac


def mask(value: str) -> str:
    if len(value) <= 2:
        return "*" * len(value)
    return value[:2] + "*" * (len(value) - 2)


def main() -> int:
    vault_addr = os.environ["VAULT_ADDR"]
    role_id = os.environ["VAULT_ROLE_ID"]
    secret_id = os.environ["VAULT_SECRET_ID"]

    client = hvac.Client(url=vault_addr)
    auth = client.auth.approle.login(role_id=role_id, secret_id=secret_id)
    client.token = auth["auth"]["client_token"]

    try:
        secret = client.secrets.kv.v2.read_secret_version(
            path="taskapi/db",
            mount_point="secret",
            raise_on_deleted_version=True,
        )
        data = secret["data"]["data"]
        version = secret["data"]["metadata"]["version"]
        print(
            f"[security] Fetched secret/taskapi/db v{version}: "
            f"user={data['username']} password={mask(data['password'])}"
        )
    finally:
        client.auth.token.revoke_self()
        print("[security] Short-lived AppRole token revoked.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
