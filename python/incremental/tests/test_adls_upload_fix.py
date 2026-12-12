import os as portfolio_os
import os
import uuid
import hashlib
from pathlib import Path

from dotenv import load_dotenv
from azure.identity import CertificateCredential
from azure.storage.filedatalake import DataLakeServiceClient

ROOT = Path(__file__).resolve().parents[2]

load_dotenv(
    ROOT / "incremental/config/.env"
)

load_dotenv(
    ROOT / "incremental/config/.env.automation",
    override=True
)

print("===== ADLS UPLOAD FIX TEST =====")

credential = CertificateCredential(
    tenant_id=os.environ["AZURE_TENANT_ID"],
    client_id=os.environ["AZURE_CLIENT_ID"],
    certificate_path=os.environ["AZURE_CERTIFICATE_PATH"]
)

storage = DataLakeServiceClient(
    account_url=(
        portfolio_os.environ["AZURE_STORAGE_ACCOUNT_URL"]
    ),
    credential=credential
)

created = False

try:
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

    payload = b"Ecommerce CDC authorization test"

    # STEP 1: Create file explicitly

    file_client.create_file()

    created = True

    print("PASS: File created")

    # STEP 2: Verify file existence

    properties = file_client.get_file_properties()

    print("PASS: File exists")

    # STEP 3: Append data

    file_client.append_data(
        data=payload,
        offset=0,
        length=len(payload)
    )

    print("PASS: Data appended")

    # STEP 4: Flush data

    file_client.flush_data(len(payload))

    print("PASS: Data flushed")

    # STEP 5: Download data

    downloaded = (
        file_client.download_file().readall()
    )

    print("PASS: Data downloaded")

    # STEP 6: Checksum validation

    original_hash = hashlib.sha256(
        payload
    ).hexdigest()

    downloaded_hash = hashlib.sha256(
        downloaded
    ).hexdigest()

    if original_hash != downloaded_hash:
        raise RuntimeError("Checksum mismatch")

    print("PASS: SHA256 checksum verified")

finally:
    try:
        if created:
            file_client.delete_file()

            print("PASS: Test file deleted")
    finally:
        storage.close()
        credential.close()

print("\nADLS UPLOAD FIX TEST: SUCCESS")
