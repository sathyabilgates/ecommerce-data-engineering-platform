import os
from pathlib import Path

from dotenv import load_dotenv
from azure.identity import CertificateCredential
from azure.keyvault.secrets import SecretClient


PROJECT_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(
    PROJECT_ROOT / "incremental/config/.env.automation",
    override=True
)

print("===== AUTOMATION AUTHENTICATION TEST =====")

certificate_path = Path(
    os.environ["AZURE_CERTIFICATE_PATH"]
).expanduser()

if not certificate_path.is_file():
    raise RuntimeError("Certificate file not found")

if certificate_path.stat().st_mode & 0o077:
    raise RuntimeError("Unsafe certificate permissions")

credential = CertificateCredential(
    tenant_id=os.environ["AZURE_TENANT_ID"],
    client_id=os.environ["AZURE_CLIENT_ID"],
    certificate_path=str(certificate_path)
)

try:
    scopes = {
        "Azure Resource Manager":
            "https://management.azure.com/.default",

        "Azure Storage":
            "https://storage.azure.com/.default",

        "Azure Key Vault":
            "https://vault.azure.net/.default"
    }

    for service, scope in scopes.items():
        token = credential.get_token(scope)

        if not token.token:
            raise RuntimeError(
                f"{service}: Empty token"
            )

        print(f"{service} authentication: PASS")

    client = SecretClient(
        vault_url=os.environ["AZURE_KEY_VAULT_URL"],
        credential=credential
    )

    secrets = [
        os.environ["MYSQL_PASSWORD_SECRET"],
        os.environ["SNOWFLAKE_PASSPHRASE_SECRET"]
    ]

    try:
        for secret_name in secrets:
            secret = client.get_secret(secret_name)

            if not secret.value:
                raise RuntimeError(
                    f"{secret_name}: Empty secret"
                )

            print(f"{secret_name}: PASS")

            del secret
    finally:
        client.close()

    print("\nAUTOMATION AUTHENTICATION: SUCCESS")

finally:
    credential.close()
