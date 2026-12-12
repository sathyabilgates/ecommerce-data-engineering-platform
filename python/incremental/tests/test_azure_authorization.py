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


# ==========================================
# 1. CONFIGURATION
# ==========================================

ROOT = Path(__file__).resolve().parents[2]

load_dotenv(
    ROOT / "incremental/config/.env"
)

load_dotenv(
    ROOT / "incremental/config/.env.automation",
    override=True
)

print("===== AZURE AUTHORIZATION TEST V2 =====")

certificate_path = Path(
    os.environ["AZURE_CERTIFICATE_PATH"]
).expanduser()

if not certificate_path.is_file():
    raise RuntimeError("Certificate file not found")

if certificate_path.stat().st_mode & 0o077:
    raise RuntimeError("Unsafe certificate permissions")


# ==========================================
# 2. CERTIFICATE AUTHENTICATION
# ==========================================

credential = CertificateCredential(
    tenant_id=os.environ["AZURE_TENANT_ID"],
    client_id=os.environ["AZURE_CLIENT_ID"],
    certificate_path=str(certificate_path)
)

passed = 0


def success(message):
    global passed
    passed += 1
    print(f"PASS [{passed}/13]: {message}")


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


# ==========================================
# 3. AZURE CLIENTS
# ==========================================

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

    # ======================================
    # 4. ADLS AUTHORIZATION
    # ======================================

    print("\n===== ADLS AUTHORIZATION =====")

    filesystem = storage.get_file_system_client(
        "incremental"
    )

    filename = (
        "_authorization_test_"
        + uuid.uuid4().hex
        + ".txt"
    )

    print("Test file:", filename)

    file_client = filesystem.get_file_client(
        filename
    )

    payload = b"Ecommerce CDC authorization test V2"

    created = False

    try:

        # TEST 1: Explicit file upload

        file_client.create_file()

        created = True

        file_client.get_file_properties()

        file_client.append_data(
            data=payload,
            offset=0,
            length=len(payload)
        )

        file_client.flush_data(
            len(payload)
        )

        success("ADLS upload authorized")

        # TEST 2: Download

        downloaded = (
            file_client.download_file().readall()
        )

        success("ADLS download authorized")

        # TEST 3: Checksum

        original_hash = hashlib.sha256(
            payload
        ).hexdigest()

        downloaded_hash = hashlib.sha256(
            downloaded
        ).hexdigest()

        if original_hash != downloaded_hash:
            raise RuntimeError(
                "ADLS checksum mismatch"
            )

        success("ADLS SHA256 checksum verified")

    finally:

        # TEST 4: Cleanup

        if created:

            file_client.delete_file()

            success("ADLS test file deleted")

    # TEST 5: Negative container access

    raw = storage.get_file_system_client(
        "raw"
    )

    expect_denied(
        lambda: next(
            iter(raw.get_paths(max_results=1)),
            None
        ),
        "Unauthorized raw container access denied"
    )


    # ======================================
    # 5. KEY VAULT AUTHORIZATION
    # ======================================

    print("\n===== KEY VAULT AUTHORIZATION =====")

    # TEST 6 and TEST 7

    required_secrets = [
        os.environ["MYSQL_PASSWORD_SECRET"],
        os.environ["SNOWFLAKE_PASSPHRASE_SECRET"]
    ]

    for secret_name in required_secrets:

        secret = vault.get_secret(
            secret_name
        )

        if not secret.value:
            raise RuntimeError(
                f"Empty secret: {secret_name}"
            )

        del secret

        success(
            f"Required secret authorized: "
            f"{secret_name}"
        )

    # TEST 8: Negative secret access

    expect_denied(
        lambda: vault.get_secret(
            "snowflake-adf-private-key"
        ),
        "Unauthorized ADF secret access denied"
    )


    # ======================================
    # 6. ADF AUTHORIZATION
    # ======================================

    print("\n===== ADF AUTHORIZATION =====")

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

    factory = os.environ[
        "AZURE_DATA_FACTORY"
    ]

    pipeline = os.environ[
        "AZURE_PIPELINE_NAME"
    ]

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

    # TEST 9: Factory read

    response = requests.get(
        base_url,
        headers=headers,
        params=params,
        timeout=60
    )

    response.raise_for_status()

    success("ADF factory read authorized")

    # TEST 10: Pipeline read

    response = requests.get(
        f"{base_url}/pipelines/{pipeline}",
        headers=headers,
        params=params,
        timeout=60
    )

    response.raise_for_status()

    success("ADF pipeline read authorized")

    # TEST 11: Pipeline history

    now = datetime.now(timezone.utc)

    time_filter = {
        "lastUpdatedAfter": (
            now - timedelta(days=7)
        ).isoformat(),

        "lastUpdatedBefore": (
            now.isoformat()
        )
    }

    body = {
        **time_filter,

        "filters": [
            {
                "operand": "PipelineName",
                "operator": "Equals",
                "values": [pipeline]
            }
        ],

        "orderBy": [
            {
                "orderBy": "RunStart",
                "order": "DESC"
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

    runs = response.json().get(
        "value", []
    )

    success("ADF pipeline history authorized")

    if not runs:
        raise RuntimeError(
            "No pipeline runs found in last 7 days"
        )

    run_id = runs[0]["runId"]

    print("Selected ADF run:", run_id)

    # TEST 12: Individual pipeline run

    response = requests.get(
        f"{base_url}/pipelineruns/{run_id}",
        headers=headers,
        params=params,
        timeout=60
    )

    response.raise_for_status()

    run_status = response.json().get(
        "status", "Unknown"
    )

    print("Selected run status:", run_status)

    success("ADF pipeline run read authorized")

    # TEST 13: Activity history

    response = requests.post(
        f"{base_url}/pipelineruns/"
        f"{run_id}/queryActivityruns",
        headers=headers,
        params=params,
        json=time_filter,
        timeout=60
    )

    response.raise_for_status()

    activities = response.json().get(
        "value", []
    )

    print(
        "Activity records found:",
        len(activities)
    )

    success("ADF activity history authorized")


    # ======================================
    # 7. FINAL VALIDATION
    # ======================================

    print("\n====================================")
    print("AZURE AUTHORIZATION SUMMARY")
    print("====================================")

    print(f"TOTAL PASSED: {passed}/13")

    if passed != 13:
        raise RuntimeError(
            "Incomplete authorization validation"
        )

    print("AZURE AUTHORIZATION TEST: SUCCESS")


except Exception as exc:

    print("\n====================================")
    print("AZURE AUTHORIZATION TEST: FAILED")
    print(f"TOTAL PASSED: {passed}/13")
    print(f"ERROR TYPE: {type(exc).__name__}")

    if isinstance(exc, HttpResponseError):
        print("HTTP STATUS:", exc.status_code)

    if isinstance(exc, requests.HTTPError):
        print("HTTP STATUS:", exc.response.status_code)

    print("====================================")

    raise


finally:

    storage.close()
    vault.close()
    credential.close()
