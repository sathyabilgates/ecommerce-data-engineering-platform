import os as portfolio_os
import json
import hashlib
import mysql.connector

from pathlib import Path
from getpass import getpass
from azure.core.exceptions import ResourceExistsError
from azure_auth import get_adls_client


BASE_DIR = Path(__file__).resolve().parent


def sha256(content):
    return hashlib.sha256(content).hexdigest()


def create_directory(fs, path):

    print(f"Checking directory: {path}")

    directory = fs.get_directory_client(path)

    try:
        directory.create_directory()

    except ResourceExistsError:
        print("Directory already exists")

    directory.get_directory_properties()

    print(f"Directory verified: {path}")

    return directory


def upload_and_verify(fs, remote_path, content):

    print(f"\nChecking file: {remote_path}")

    remote_file = fs.get_file_client(remote_path)

    if remote_file.exists():

        print("Remote file already exists")

        remote_content = (
            remote_file.download_file().readall()
        )

        if sha256(remote_content) != sha256(content):
            raise ValueError(
                f"Existing file checksum mismatch: {remote_path}"
            )

    else:

        print("Creating remote file...")

        remote_file.create_file()

        print("File created successfully")

        print("Appending data...")

        remote_file.append_data(
            data=content,
            offset=0,
            length=len(content)
        )

        print("Flushing data...")

        remote_file.flush_data(len(content))

        print("File uploaded successfully")

        print("Downloading for verification...")

        remote_content = (
            remote_file.download_file().readall()
        )

    local_hash = sha256(content)
    remote_hash = sha256(remote_content)

    if local_hash != remote_hash:
        raise ValueError("Remote SHA-256 mismatch")

    print(f"SHA-256: {remote_hash}")
    print("Remote Integrity Check: PASS")

    return remote_hash


def main():

    print("===== CDC UPLOAD STARTED =====")

    conn = None
    cursor = None
    adls_client = None

    try:

        password = getpass("MySQL Password: ")

        print("Connecting to MySQL...")

        conn = mysql.connector.connect(
            host="localhost",
            user="ecommerce_user",
            password=password,
            database="ecommerce_cdc",
            autocommit=True,
            connection_timeout=15
        )

        cursor = conn.cursor(dictionary=True)

        print("MySQL Connection: SUCCESS")

        cursor.execute("""
            SELECT *
            FROM cdc_batch_control
            WHERE batch_status = 'EXTRACTED'
        """)

        batches = cursor.fetchall()

        if not batches:
            print("No EXTRACTED batch available.")
            return

        if len(batches) != 1:
            raise ValueError("Multiple extracted batches")

        batch = batches[0]
        batch_id = batch["batch_id"]

        print(f"\nBatch ID: {batch_id}")
        print(f"Total Events: {batch['total_events']}")

        data_file = Path(
            batch["extracted_file_path"]
        )

        manifest_file = (
            BASE_DIR / "manifests" /
            f"{batch_id}_manifest.json"
        )

        print("Reading local files...")

        data_content = data_file.read_bytes()

        manifest_content = manifest_file.read_bytes()

        manifest = json.loads(manifest_content)

        if manifest["batch_id"] != batch_id:
            raise ValueError("Batch ID mismatch")

        if manifest["file_name"] != data_file.name:
            raise ValueError("File name mismatch")

        if manifest["total_events"] != batch["total_events"]:
            raise ValueError("Event count mismatch")

        if len(data_content.splitlines()) != batch["total_events"]:
            raise ValueError("JSONL record count mismatch")

        if len(data_content) != manifest["file_size_bytes"]:
            raise ValueError("File size mismatch")

        if sha256(data_content) != manifest["sha256"]:
            raise ValueError("Local checksum mismatch")

        print("Local File Validation: PASS")

        print("\nConnecting to Azure ADLS...")

        adls_client = get_adls_client()

        fs = adls_client.get_file_system_client(
            "incremental"
        )

        fs.get_file_system_properties()

        print("ADLS Connection: SUCCESS")

        create_directory(fs, "cdc")

        remote_directory = f"cdc/{batch_id}"

        create_directory(fs, remote_directory)

        data_path = (
            f"{remote_directory}/{data_file.name}"
        )

        manifest_path = (
            f"{remote_directory}/{manifest_file.name}"
        )

        print("\nUploading JSONL file...")

        data_hash = upload_and_verify(
            fs,
            data_path,
            data_content
        )

        print("\nUploading manifest file...")

        manifest_hash = upload_and_verify(
            fs,
            manifest_path,
            manifest_content
        )

        adls_path = (
            f"abfss://incremental@{portfolio_os.environ['AZURE_STORAGE_ACCOUNT']}.dfs.core.windows.net/{data_path}"
        )

        print("\nUpdating MySQL batch status...")

        cursor.callproc(
            "sp_update_batch_status",
            (
                batch_id,
                "UPLOADED",
                adls_path,
                None
            )
        )

        for result in cursor.stored_results():
            result.fetchall()

        cursor.execute("""
            SELECT batch_status
            FROM cdc_batch_control
            WHERE batch_id = %s
        """, (batch_id,))

        status = cursor.fetchone()["batch_status"]

        if status != "UPLOADED":
            raise ValueError("Batch status update failed")

        print("\n===== CDC UPLOAD REPORT =====")

        print(f"Batch ID       : {batch_id}")
        print(f"Total Events   : {batch['total_events']}")
        print(f"Data SHA-256   : {data_hash}")
        print(f"Manifest Hash  : {manifest_hash}")
        print(f"ADLS Path      : {adls_path}")
        print("Integrity Check: PASS")
        print(f"Batch Status   : {status}")
        print("Upload         : SUCCESS")

    except Exception as error:

        print(f"\nUpload Failed: {error}")
        raise

    finally:

        if adls_client is not None:
            adls_client.close()

        if cursor is not None:
            cursor.close()

        if conn is not None:
            conn.close()

        print("\nConnections closed")


if __name__ == "__main__":
    main()
