import os as portfolio_os
import os
import hashlib
import uuid
from pathlib import Path
from datetime import datetime, timedelta, timezone

import requests

from dotenv import load_dotenv
from azure.identity import CertificateCredential
from azure.storage.filedatalake import DataLakeServiceClient
from azure.keyvault.secrets import SecretClient
from azure.core.exceptions import HttpResponseError


ROOT = Path(__file__).resolve().parents[2]

load_dotenv(ROOT / "incremental/config/.env")
load_dotenv(
    ROOT / "incremental/config/.env.automation",
    override=True
)

credential = CertificateCredential(
    tenant_id=os.environ["AZURE_TENANT_ID"],
    client_id=os.environ["AZURE_CLIENT_ID"],
    certificate_path=os.environ["AZURE_CERTIFICATE_PATH"]
)

passed = 0


def success(message):
    global passed
    passed += 1
    print(f"PASS: {message}")


def expect_denied(operation, message):
    try:
        operation()
    except HttpResponseError as exc:
        if exc.status_code != 403:
            raise
        success(message)
    else:
        raise RuntimeError(
            f"SECURITY FAILURE: {message}"
        )


print("===== AZURE AUTHORIZATION TEST =====")

storage = DataLakeServiceClient(
    account_url=(
        portfolio_os.environ["AZURE_STORAGE_ACCOUNT_URL"]
    ),
    credential=credential
)

vault = SecretClient(
    vault_url=os.environ["AZURE_KEY_VAULT_URL"],
    credential=credential
)

try:
    # TEST 1: Upload isolated test file

    filesystem = storage.get_file_system_client(
        "incremental"
    )

    filename = (
        "_authorization_test_"
        + uuid.uuid4().hex
        + ".txt"
    )

    file_client = filesystem.get_file_client(
        filename
    )

    payload = b"Ecommerce CDC authorization test"

    uploaded = False

    try:
        file_client.upload_data(
            payload,
            overwrite=False
        )

        uploaded = True

        success("ADLS upload authorized")

        # TEST 2: Download

        downloaded = (
            file_client.download_file().readall()
        )

        success("ADLS download authorized")

        # TEST 3: Checksum

        if (
            hashlib.sha256(payload).hexdigest()
            !=
            hashlib.sha256(downloaded).hexdigest()
        ):
            raise RuntimeError("Checksum mismatch")

        success("ADLS checksum verified")

    finally:
        if uploaded:
            file_client.delete_file()
            success("ADLS test file deleted")

    # TEST 5: Unauthorized container access

    raw = storage.get_file_system_client("raw")

    expect_denied(
        lambda: next(
            iter(raw.get_paths(max_results=1)),
            None
        ),
        "Unauthorized raw container access denied"
    )

    # TEST 6: Read required Key Vault secrets

    for name in [
        portfolio_os.environ["MYSQL_PASSWORD_SECRET"],
        portfolio_os.environ["SNOWFLAKE_PASSPHRASE_SECRET"]
    ]:
        secret = vault.get_secret(name)

        if not secret.value:
            raise RuntimeError("Empty secret")

        del secret

        success(f"Required secret authorized: {name}")

    # TEST 8: Deny access to ADF secret

    expect_denied(
        lambda: vault.get_secret(
            "snowflake-adf-private-key"
        ),
        "Unauthorized ADF secret access denied"
    )

    # ADF authorization tests

    token = credential.get_token(
        "https://management.azure.com/.default"
    ).token

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }

    subscription = os.environ[
        "AZURE_SUBSCRIPTION_ID"
    ]

    resource_group = os.environ[
        "AZURE_RESOURCE_GROUP"
    ]

    factory = os.environ["AZURE_DATA_FACTORY"]

    pipeline = os.environ["AZURE_PIPELINE_NAME"]

    base_url = (
        "https://management.azure.com"
        f"/subscriptions/{subscription}"
        f"/resourceGroups/{resource_group}"
        "/providers/Microsoft.DataFactory"
        f"/factories/{factory}"
    )

    params = {
        "api-version": "2018-06-01"
    }

    # TEST 9: Read factory

    response = requests.get(
        base_url,
        headers=headers,
        params=params,
        timeout=60
    )

    response.raise_for_status()

    success("ADF factory read authorized")

    # TEST 10: Read pipeline

    response = requests.get(
        f"{base_url}/pipelines/{pipeline}",
        headers=headers,
        params=params,
        timeout=60
    )

    response.raise_for_status()

    success("ADF pipeline read authorized")

    # TEST 11: Query pipeline history

    now = datetime.now(timezone.utc)

    time_filter = {
        "lastUpdatedAfter": (
            now - timedelta(days=7)
        ).isoformat(),

        "lastUpdatedBefore": now.isoformat()
    }

    body = {
        **time_filter,
        "filters": [
            {
                "operand": "PipelineName",
                "operator": "Equals",
                "values": [pipeline]
            }
        ]
    }

    response = requests.post(
        f"{base_url}/queryPipelineRuns",
        headers=headers,
        params=params,
        json=body,
        timeout=60
    )

    response.raise_for_status()

    runs = response.json().get("value", [])

    success("ADF pipeline history authorized")

    if not runs:
        raise RuntimeError(
            "No recent pipeline runs available"
        )

    run_id = runs[0]["runId"]

    # TEST 12: Read individual run

    response = requests.get(
        f"{base_url}/pipelineruns/{run_id}",
        headers=headers,
        params=params,
        timeout=60
    )

    response.raise_for_status()

    success("ADF pipeline run read authorized")

    # TEST 13: Query activity history

    response = requests.post(
        f"{base_url}/pipelineruns/"
        f"{run_id}/queryActivityruns",
        headers=headers,
        params=params,
        json=time_filter,
        timeout=60
    )

    response.raise_for_status()

    success("ADF activity history authorized")

    print(f"\nTOTAL PASSED: {passed}/13")

    print("AZURE AUTHORIZATION TEST: SUCCESS")

finally:
    storage.close()
    vault.close()
    credential.close()
