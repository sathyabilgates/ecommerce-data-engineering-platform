import os
import json
import hashlib
import mysql.connector

from pathlib import Path
from getpass import getpass
from datetime import datetime, timezone
from collections import Counter


# 1. Directory configuration

os.umask(0o077)

BASE_DIR = Path(__file__).resolve().parent

BATCH_DIR = BASE_DIR / "batches"
MANIFEST_DIR = BASE_DIR / "manifests"

BATCH_DIR.mkdir(parents=True, exist_ok=True)
MANIFEST_DIR.mkdir(parents=True, exist_ok=True)


# 2. MySQL connection

conn = mysql.connector.connect(
    host="localhost",
    user="ecommerce_user",
    password=getpass("MySQL Password: "),
    database="ecommerce_cdc",
    autocommit=True
)

cursor = conn.cursor(dictionary=True)


# 3. Helper functions

def parse_json(value):
    if isinstance(value, (str, bytes)):
        return json.loads(value)
    return value


def atomic_write(path, content):

    if path.exists():
        if path.read_bytes() != content:
            raise ValueError(
                f"Existing file content mismatch: {path}"
            )
        return

    temp_path = path.with_suffix(path.suffix + ".tmp")

    with open(temp_path, "wb") as file:
        file.write(content)
        file.flush()
        os.fsync(file.fileno())

    os.replace(temp_path, path)


# 4. Extraction process

try:

    cursor.execute("SET time_zone = '+00:00'")

    cursor.execute("""
        SELECT *
        FROM cdc_batch_control
        WHERE batch_status = 'CREATED'
        ORDER BY started_at
    """)

    batches = cursor.fetchall()

    if not batches:
        print("No CREATED batch available.")
        raise SystemExit(0)

    if len(batches) != 1:
        raise ValueError("Multiple CREATED batches found")

    batch = batches[0]
    batch_id = batch["batch_id"]

    print(f"Batch ID: {batch_id}")

    cursor.execute("""
        SELECT
            event_id,
            table_name,
            record_id,
            operation_type,
            old_data,
            new_data,
            event_timestamp,
            batch_id,
            processing_status
        FROM cdc_change_log
        WHERE batch_id = %s
        ORDER BY event_id
    """, (batch_id,))

    events = cursor.fetchall()


    # 5. Batch validation

    if not events:
        raise ValueError("Batch contains no events")

    if len(events) != batch["total_events"]:
        raise ValueError("Event count mismatch")

    event_ids = [e["event_id"] for e in events]

    if len(event_ids) != len(set(event_ids)):
        raise ValueError("Duplicate event IDs")

    if min(event_ids) != batch["min_event_id"]:
        raise ValueError("Minimum event ID mismatch")

    if max(event_ids) != batch["max_event_id"]:
        raise ValueError("Maximum event ID mismatch")

    operations = Counter(
        e["operation_type"] for e in events
    )

    expected_operations = {
        "INSERT": batch["insert_events"],
        "UPDATE": batch["update_events"],
        "DELETE": batch["delete_events"]
    }

    if any(
        operations[op] != count
        for op, count in expected_operations.items()
    ):
        raise ValueError("Operation count mismatch")


    # 6. JSONL data preparation

    primary_keys = {
        "customers": "customer_id",
        "products": "product_id",
        "orders": "order_id",
        "order_items": "order_item_id",
        "payments": "payment_id",
        "delivery": "delivery_id"
    }

    records = []

    for event in events:

        if event["processing_status"] != "PROCESSING":
            raise ValueError("Invalid event status")

        table = event["table_name"]
        operation = event["operation_type"]

        if table not in primary_keys:
            raise ValueError("Invalid table name")

        old_data = parse_json(event["old_data"])
        new_data = parse_json(event["new_data"])

        if operation == "INSERT":
            valid = (
                old_data is None
                and isinstance(new_data, dict)
            )

        elif operation == "UPDATE":
            valid = (
                isinstance(old_data, dict)
                and isinstance(new_data, dict)
            )

        elif operation == "DELETE":
            valid = (
                isinstance(old_data, dict)
                and new_data is None
            )

        else:
            valid = False

        if not valid:
            raise ValueError("Invalid CDC JSON structure")

        pk = primary_keys[table]

        for payload in (old_data, new_data):
            if payload is not None:
                if payload.get(pk) != event["record_id"]:
                    raise ValueError(
                        "Source primary key mismatch"
                    )

        record = {
            "event_id": event["event_id"],
            "batch_id": batch_id,
            "table_name": table,
            "record_id": event["record_id"],
            "operation_type": operation,
            "old_data": old_data,
            "new_data": new_data,
            "event_timestamp": (
                event["event_timestamp"]
                .replace(tzinfo=timezone.utc)
                .isoformat(timespec="microseconds")
            )
        }

        records.append(record)


    # 7. Write JSONL file

    batch_file = BATCH_DIR / f"{batch_id}.jsonl"

    content = "".join(
        json.dumps(
            record,
            ensure_ascii=False,
            separators=(",", ":")
        ) + "\n"
        for record in records
    ).encode("utf-8")

    atomic_write(batch_file, content)


    # 8. Generate SHA-256 checksum

    file_hash = hashlib.sha256(
        batch_file.read_bytes()
    ).hexdigest()


    # 9. Create batch manifest

    manifest = {
        "schema_version": 1,
        "batch_id": batch_id,
        "file_name": batch_file.name,
        "file_format": "JSONL",
        "total_events": len(records),
        "insert_events": operations["INSERT"],
        "update_events": operations["UPDATE"],
        "delete_events": operations["DELETE"],
        "min_event_id": min(event_ids),
        "max_event_id": max(event_ids),
        "file_size_bytes": batch_file.stat().st_size,
        "sha256": file_hash
    }

    manifest_file = (
        MANIFEST_DIR / f"{batch_id}_manifest.json"
    )

    atomic_write(
        manifest_file,
        json.dumps(
            manifest,
            indent=4
        ).encode("utf-8")
    )


    # 10. Update batch status

    cursor.callproc(
        "sp_update_batch_status",
        (
            batch_id,
            "EXTRACTED",
            str(batch_file),
            None
        )
    )

    for result in cursor.stored_results():
        result.fetchall()


    # 11. Final output

    print("\n===== CDC EXTRACTION REPORT =====")
    print(f"Batch ID       : {batch_id}")
    print(f"Total Events   : {len(records)}")
    print(f"INSERT Events  : {operations['INSERT']}")
    print(f"UPDATE Events  : {operations['UPDATE']}")
    print(f"DELETE Events  : {operations['DELETE']}")
    print(f"SHA-256        : {file_hash}")
    print(f"Data File      : {batch_file}")
    print(f"Manifest File  : {manifest_file}")
    print("Batch Status   : EXTRACTED")
    print("Extraction     : SUCCESS")

except Exception as error:

    print(f"Extraction failed: {error}")
    raise

finally:

    cursor.close()
    conn.close()
