import os
import sys
import json
import subprocess

from pathlib import Path
from datetime import datetime, timezone

os.umask(0o077)

BASE_DIR = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(BASE_DIR))

from azure_auth import get_secret

from run_cdc_pipeline import (
    mysql_connection,
    load_snowflake_key,
    secure_snowflake_connection
)

REPORT_DIR = BASE_DIR / "logs" / "health"
REPORT_DIR.mkdir(parents=True, exist_ok=True)

checks = []


def record(name, status, details):

    checks.append({
        "check": name,
        "status": status,
        "details": details
    })

    print(f"[{status}] {name}: {details}")


def check_zero(name, value):

    value = int(value or 0)

    record(
        name,
        "PASS" if value == 0 else "CRITICAL",
        value
    )


def query(cursor, sql):

    cursor.execute(sql)

    row = cursor.fetchone()

    if isinstance(row, dict):
        return next(iter(row.values()))

    return row[0]


def get_batches(cursor, sql):

    cursor.execute(sql)

    result = {}

    for row in cursor.fetchall():

        if isinstance(row, dict):
            row = list(row.values())

        batch_id = row[0]

        if batch_id in result:
            raise ValueError("Duplicate batch ID")

        result[batch_id] = tuple(
            int(value) for value in row[1:]
        )

    return result


def check_mysql():

    conn = None
    cursor = None

    try:

        password = get_secret(
            "MYSQL_PASSWORD_SECRET"
        )

        conn = mysql_connection(password)

        del password

        cursor = conn.cursor()

        query(cursor, "SELECT 1")

        record("MySQL connectivity", "PASS", "Connected")

        check_zero(
            "Incomplete CDC batches",
            query(cursor, """
                SELECT COUNT(*)
                FROM ecommerce_cdc.cdc_batch_control
                WHERE batch_status <> 'SUCCESS'
            """)
        )

        check_zero(
            "Processing or failed events",
            query(cursor, """
                SELECT COUNT(*)
                FROM ecommerce_cdc.cdc_change_log
                WHERE processing_status
                IN ('PROCESSING', 'FAILED')
            """)
        )

        pending_age = query(cursor, """
            SELECT COALESCE(
                TIMESTAMPDIFF(
                    MINUTE,
                    MIN(event_timestamp),
                    CURRENT_TIMESTAMP
                ), 0
            )
            FROM ecommerce_cdc.cdc_change_log
            WHERE processing_status = 'PENDING'
        """)

        record(
            "Pending event age",
            "WARNING" if pending_age > 1560 else "PASS",
            f"{pending_age} minutes"
        )

        check_zero(
            "Unresolved retries",
            query(cursor, """
                SELECT COUNT(*)
                FROM ecommerce_cdc.cdc_retry_audit
                WHERE retry_status IN (
                    'PREPARED',
                    'SUBMITTED',
                    'RECOVERY_REQUIRED'
                )
            """)
        )

        return get_batches(cursor, """
            SELECT
                batch_id,
                total_events,
                insert_events,
                update_events,
                delete_events
            FROM ecommerce_cdc.cdc_batch_control
            WHERE batch_status = 'SUCCESS'
        """)

    except Exception as exc:

        record(
            "MySQL monitoring",
            "CRITICAL",
            type(exc).__name__
        )

        return None

    finally:

        if cursor is not None:
            cursor.close()

        if conn is not None:
            conn.close()


def check_snowflake():

    conn = None
    cursor = None

    try:

        private_key = load_snowflake_key()

        conn = secure_snowflake_connection(
            private_key
        )

        del private_key

        cursor = conn.cursor()

        query(cursor, "SELECT 1")

        record(
            "Snowflake connectivity",
            "PASS",
            "Connected"
        )

        check_zero(
            "Duplicate Snowflake events",
            query(cursor, """
                SELECT COUNT(*)
                FROM (
                    SELECT EVENT_ID
                    FROM ECOMMERCE_DB.CDC.PARSED_EVENTS
                    GROUP BY EVENT_ID
                    HAVING COUNT(*) > 1
                )
            """)
        )

        check_zero(
            "Unprocessed Snowflake events",
            query(cursor, """
                SELECT COUNT(*)
                FROM ECOMMERCE_DB.CDC.PARSED_EVENTS
                WHERE PROCESSING_STATUS
                IS DISTINCT FROM 'PROCESSED'
            """)
        )

        check_zero(
            "Receipt reconciliation failures",
            query(cursor, """
                SELECT COUNT(*)
                FROM ECOMMERCE_DB.CDC.BATCH_RECEIPTS
                WHERE BATCH_STATUS
                      IS DISTINCT FROM 'SUCCESS'
                   OR TOTAL_EVENTS IS NULL
                   OR ROWS_INSERTED
                      IS DISTINCT FROM INSERT_EVENTS
                   OR ROWS_UPDATED
                      IS DISTINCT FROM UPDATE_EVENTS
                   OR ROWS_DELETED
                      IS DISTINCT FROM DELETE_EVENTS
                   OR TOTAL_EVENTS IS DISTINCT FROM
                      (
                          ROWS_INSERTED +
                          ROWS_UPDATED +
                          ROWS_DELETED
                      )
            """)
        )

        return get_batches(cursor, """
            SELECT
                BATCH_ID,
                TOTAL_EVENTS,
                ROWS_INSERTED,
                ROWS_UPDATED,
                ROWS_DELETED
            FROM ECOMMERCE_DB.CDC.BATCH_RECEIPTS
            WHERE BATCH_STATUS = 'SUCCESS'
        """)

    except Exception as exc:

        record(
            "Snowflake monitoring",
            "CRITICAL",
            type(exc).__name__
        )

        return None

    finally:

        if cursor is not None:
            cursor.close()

        if conn is not None:
            conn.close()


def check_reconciliation(mysql_batches, sf_batches):

    if mysql_batches is None or sf_batches is None:

        record(
            "Cross-system reconciliation",
            "CRITICAL",
            "Unable to compare both systems"
        )

        return

    missing = set(mysql_batches) - set(sf_batches)

    extra = set(sf_batches) - set(mysql_batches)

    mismatched = [
        batch_id
        for batch_id in mysql_batches.keys()
        & sf_batches.keys()
        if mysql_batches[batch_id]
        != sf_batches[batch_id]
    ]

    details = {
        "mysql_batches": len(mysql_batches),
        "snowflake_batches": len(sf_batches),
        "missing_in_snowflake": len(missing),
        "extra_in_snowflake": len(extra),
        "mismatched_batches": len(mismatched)
    }

    status = (
        "CRITICAL"
        if missing or extra or mismatched
        else "PASS"
    )

    record(
        "Cross-system reconciliation",
        status,
        details
    )


def check_certificate():

    certificate = (
        Path.home()
        / ".azure"
        / "ecommerce_cdc"
        / "ecommerce_azure_certificate.crt"
    )

    if not certificate.is_file():

        record(
            "Certificate validity",
            "CRITICAL",
            "Certificate not found"
        )

        return

    try:

        expiry = subprocess.run(
            [
                "openssl", "x509",
                "-in", str(certificate),
                "-noout", "-enddate"
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=15
        )

        date_text = expiry.stdout.strip().split(
            "=", 1
        )[1]

        expires_at = datetime.strptime(
            date_text,
            "%b %d %H:%M:%S %Y %Z"
        ).replace(tzinfo=timezone.utc)

        remaining = (
            expires_at - datetime.now(timezone.utc)
        ).total_seconds()

        if remaining <= 0:
            status = "CRITICAL"
        elif remaining <= 30 * 86400:
            status = "WARNING"
        else:
            status = "PASS"

        record(
            "Certificate validity",
            status,
            f"{int(remaining / 86400)} days remaining"
        )

    except Exception as exc:

        record(
            "Certificate validity",
            "CRITICAL",
            type(exc).__name__
        )


def check_automation_logs():

    log_dir = BASE_DIR / "logs" / "automation"

    logs = list(log_dir.glob("cdc_*.log"))

    if not logs:

        record(
            "Automation logs",
            "CRITICAL",
            "No execution logs found"
        )

        return

    latest = max(
        logs,
        key=lambda file: file.stat().st_mtime
    )

    age_hours = (
        datetime.now(timezone.utc).timestamp()
        - latest.stat().st_mtime
    ) / 3600

    content = latest.read_text(
        encoding="utf-8",
        errors="replace"
    )

    lines = content.splitlines()

    successful = (
        "CDC AUTOMATION: SUCCESS" in lines
        and bool(lines)
        and lines[-1].strip() == "Exit code: 0"
    )

    if not successful:
        status = "CRITICAL"
    elif age_hours > 26:
        status = "CRITICAL"
    else:
        status = "PASS"

    record(
        "Automation logs",
        status,
        {
            "latest_log": latest.name,
            "age_hours": round(age_hours, 2),
            "successful": successful
        }
    )



def check_curated_logs():

    log_dir = BASE_DIR / "logs" / "automation"

    logs = list(log_dir.glob("curated_*.log"))

    if not logs:

        record(
            "Curated automation",
            "CRITICAL",
            "No curated execution logs found"
        )

        return

    latest = max(
        logs,
        key=lambda file: file.stat().st_mtime
    )

    age_hours = (
        datetime.now(timezone.utc).timestamp()
        - latest.stat().st_mtime
    ) / 3600

    content = latest.read_text(
        encoding="utf-8",
        errors="replace"
    )

    lines = content.splitlines()

    run_ids = [
        line.split("CURATED_RUN_ID:", 1)[1].strip()
        for line in lines
        if "CURATED_RUN_ID:" in line
    ]

    successful = (
        bool(lines)
        and bool(run_ids)
        and "Curated status: SUCCESS" in lines
        and lines[-1].strip() == "Exit code: 0"
    )

    if not successful or age_hours > 26:

        status = "CRITICAL"

    else:

        status = "PASS"

    record(
        "Curated automation",
        status,
        {
            "latest_log": latest.name,
            "age_hours": round(age_hours, 2),
            "adf_run_id": run_ids[-1] if run_ids else None,
            "successful": successful
        }
    )



def run_isolated_check(function_name):

    worker_code = """
import sys
import json
import runpy

module = runpy.run_path(
    sys.argv[1],
    run_name="health_worker"
)

result = module[sys.argv[2]]()

print(
    "__HEALTH_RESULT__" + json.dumps({
        "checks": module["checks"],
        "result": result
    }),
    flush=True
)
"""

    try:

        completed = subprocess.run(
            [
                sys.executable,
                "-u",
                "-c",
                worker_code,
                str(Path(__file__).resolve()),
                function_name
            ],
            capture_output=True,
            text=True,
            timeout=300
        )

        if completed.stderr:
            print(
                completed.stderr,
                file=sys.stderr,
                end=""
            )

        result_lines = []

        for line in completed.stdout.splitlines():

            if line.startswith("__HEALTH_RESULT__"):

                result_lines.append(
                    line[len("__HEALTH_RESULT__"):]
                )

            else:

                print(line)

        if completed.returncode != 0:

            record(
                function_name + " subprocess",
                "CRITICAL",
                {
                    "exit_code": completed.returncode
                }
            )

            return None

        if len(result_lines) != 1:

            record(
                function_name + " subprocess",
                "CRITICAL",
                "Invalid worker response"
            )

            return None

        payload = json.loads(result_lines[0])

        checks.extend(payload["checks"])

        result = payload["result"]

        if isinstance(result, dict):

            return {
                key: tuple(value)
                for key, value in result.items()
            }

        return result

    except Exception as exc:

        record(
            function_name + " subprocess",
            "CRITICAL",
            type(exc).__name__
        )

        return None


def main():

    print("===== ECOMMERCE HEALTH MONITOR =====")

    mysql_batches = run_isolated_check(
        "check_mysql"
    )

    sf_batches = run_isolated_check(
        "check_snowflake"
    )

    check_reconciliation(
        mysql_batches,
        sf_batches
    )

    check_certificate()

    check_automation_logs()
    check_curated_logs()

    critical = sum(
        c["status"] == "CRITICAL"
        for c in checks
    )

    warnings = sum(
        c["status"] == "WARNING"
        for c in checks
    )

    passed = sum(
        c["status"] == "PASS"
        for c in checks
    )

    if critical:
        overall = "CRITICAL"
        exit_code = 2
    elif warnings:
        overall = "WARNING"
        exit_code = 1
    else:
        overall = "HEALTHY"
        exit_code = 0

    now = datetime.now(timezone.utc)

    report = {
        "generated_at": now.isoformat(),
        "overall_status": overall,
        "passed": passed,
        "warnings": warnings,
        "critical": critical,
        "checks": checks
    }

    report_file = REPORT_DIR / (
        "health_"
        + now.strftime("%Y%m%d_%H%M%S_%f")
        + ".json"
    )

    report_file.write_text(
        json.dumps(report, indent=4),
        encoding="utf-8"
    )

    print("\n===== HEALTH SUMMARY =====")
    print(f"Passed   : {passed}")
    print(f"Warnings : {warnings}")
    print(f"Critical : {critical}")
    print(f"Status   : {overall}")
    print(f"Report   : {report_file}")

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
