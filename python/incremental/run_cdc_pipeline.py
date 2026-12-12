import os
import sys
import json
import time
import re
import hashlib
import subprocess
import fcntl

from pathlib import Path
from azure_auth import automation_config, get_credential, get_secret
from datetime import datetime, timezone

import requests
import mysql.connector
import snowflake.connector
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from dotenv import dotenv_values


os.umask(0o077)

BASE_DIR = Path(__file__).resolve().parent

config = dotenv_values(
    BASE_DIR / "config" / ".env"
)

REPORT_DIR = BASE_DIR / "reports"
REPORT_DIR.mkdir(exist_ok=True)

API_VERSION = "2018-06-01"


def log(message):

    timestamp = datetime.now().strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    print(
        f"[{timestamp}] {message}",
        flush=True
    )


def mysql_connection(password):

    return mysql.connector.connect(
        host=config["MYSQL_HOST"],
        port=int(config["MYSQL_PORT"]),
        user=config["MYSQL_USER"],
        password=password,
        database=config["MYSQL_DATABASE"],
        autocommit=True
    )


def call_mysql(connection, procedure, args=()):

    cursor = connection.cursor()

    try:
        cursor.callproc(procedure, args)

        for result in cursor.stored_results():
            result.fetchall()

    finally:
        cursor.close()


def get_active_batch(connection):

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT *
            FROM ecommerce_cdc.cdc_batch_control
            WHERE batch_status <> 'SUCCESS'
            ORDER BY started_at
        """)

        rows = cursor.fetchall()

        if len(rows) > 1:
            raise RuntimeError(
                "Multiple incomplete batches found"
            )

        return rows[0] if rows else None

    finally:
        cursor.close()


def run_worker(script_name, password):

    log(f"Executing {script_name}")

    result = subprocess.run(
        [
            sys.executable,
            str(
                BASE_DIR /
                "orchestration" /
                "run_worker.py"
            ),
            script_name
        ],
        input=password + "\n",
        text=True,
        cwd=str(BASE_DIR.parent),
        timeout=600
    )

    if result.returncode != 0:
        raise RuntimeError(
            f"Worker failed: {script_name}"
        )

    log(f"{script_name}: SUCCESS")


def azure_headers():
    token = get_credential().get_token('https://management.azure.com/.default')
    return {'Authorization': f'Bearer {token.token}', 'Content-Type': 'application/json'}


def get_adf_base_url():
    subscription = automation_config()['AZURE_SUBSCRIPTION_ID']
    return (
        'https://management.azure.com'
        f'/subscriptions/{subscription}'
        f'/resourceGroups/{config["AZURE_RESOURCE_GROUP"]}'
        '/providers/Microsoft.DataFactory'
        f'/factories/{config["AZURE_DATA_FACTORY"]}'
    )


def read_manifest(batch_id):

    if not re.fullmatch(
        r"BATCH_[0-9a-fA-F-]{36}",
        batch_id
    ):
        raise RuntimeError("Invalid batch ID")

    manifest_path = (
        BASE_DIR / "manifests" /
        f"{batch_id}_manifest.json"
    )

    manifest = json.loads(
        manifest_path.read_text(
            encoding="utf-8"
        )
    )

    if manifest["batch_id"] != batch_id:
        raise RuntimeError(
            "Manifest batch ID mismatch"
        )

    expected_name = f"{batch_id}.jsonl"

    if manifest["file_name"] != expected_name:
        raise RuntimeError(
            "Manifest filename mismatch"
        )

    data_path = (
        BASE_DIR / "batches" / expected_name
    )

    data = data_path.read_bytes()

    actual_hash = hashlib.sha256(data).hexdigest()

    if actual_hash != manifest["sha256"]:
        raise RuntimeError("Data checksum mismatch")

    if len(data) != manifest["file_size_bytes"]:
        raise RuntimeError("File size mismatch")

    if len(data.splitlines()) != manifest["total_events"]:
        raise RuntimeError("Event count mismatch")

    log("Local manifest and checksum: PASS")

    return manifest


def save_report(report):

    path = (
        REPORT_DIR /
        f"{report['batch_id']}_execution.json"
    )

    temporary = path.with_suffix(".tmp")

    temporary.write_text(
        json.dumps(report, indent=4),
        encoding="utf-8"
    )

    with temporary.open("rb") as handle:
        os.fsync(handle.fileno())
    os.replace(temporary, path)
    directory_fd = os.open(REPORT_DIR, os.O_RDONLY)
    try:
        os.fsync(directory_fd)
    finally:
        os.close(directory_fd)


def trigger_adf(base_url, batch_id, manifest, force=False):

    pipeline = config["AZURE_PIPELINE_NAME"]

    url = (
        f"{base_url}/pipelines/"
        f"{pipeline}/createRun"
    )

    parameters = {
        "p_batch_id": batch_id,
        "p_folder_path": f"cdc/{batch_id}",
        "p_data_file_name": manifest["file_name"],
        "p_manifest_file_name":
            f"{batch_id}_manifest.json",
        "p_expected_sha256": manifest["sha256"],
        "p_test_force_failure": force
    }

    response = requests.post(
        url,
        headers=azure_headers(),
        params={"api-version": API_VERSION},
        json=parameters,
        timeout=60
    )

    response.raise_for_status()

    return response.json()["runId"]


def read_run(base_url, run_id):
    for attempt in range(4):
        try:
            response = requests.get(f"{base_url}/pipelineruns/{run_id}",
                headers=azure_headers(), params={"api-version": API_VERSION}, timeout=60)
            response.raise_for_status()
            return response.json()
        except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as exc:
            if isinstance(exc, requests.HTTPError) and exc.response.status_code not in (401, 408, 429, 500, 502, 503, 504):
                raise
            if attempt == 3:
                raise
            time.sleep(30 * 2**attempt)


def monitor_adf(base_url, run_id):
    start = time.monotonic()
    while True:
        result = read_run(base_url, run_id)
        status = result["status"]
        log(f"ADF Status: {status}")
        if status in ("Succeeded", "Failed", "Cancelled"):
            return status
        if time.monotonic() - start >= int(config.get("ADF_TIMEOUT_SECONDS", 1800)):
            raise TimeoutError("Monitoring timeout; preserve run ID")
        time.sleep(int(config.get("ADF_POLL_INTERVAL", 15)))


def history(base_url, batch_id, started):
    from datetime import timedelta
    now = datetime.now(timezone.utc)
    if not now - timedelta(days=7) <= datetime.fromisoformat(started) <= now:
        raise RuntimeError("Outside history window")
    body = {"lastUpdatedAfter": (now-timedelta(days=7)).isoformat(),
            "lastUpdatedBefore": now.isoformat(),
            "filters": [{"operand":"PipelineName","operator":"Equals","values":[config["AZURE_PIPELINE_NAME"]]}]}
    return query_pages(base_url + "/queryPipelineRuns", body, batch_id)


def query_pages(url, body, batch_id=None):
    seen = set(); rows = []
    while True:
        response = requests.post(url, headers=azure_headers(), params={"api-version": API_VERSION}, json=body, timeout=60)
        response.raise_for_status(); result = response.json()
        for row in result["value"]:
            if batch_id is None:
                rows.append(row)
            else:
                params = row.get("parameters") or {}
                if not params.get("p_batch_id"):
                    raise RuntimeError("History parameters unavailable")
                if params["p_batch_id"] == batch_id:
                    rows.append(row)
        token = result.get("continuationToken")
        if not token: return rows
        if token in seen: raise RuntimeError("Repeated continuation token")
        seen.add(token); body["continuationToken"] = token


def controlled_failure(base_url, run_id):
    from datetime import timedelta
    now = datetime.now(timezone.utc)
    rows = query_pages(f"{base_url}/pipelineruns/{run_id}/queryActivityRuns", {
        "lastUpdatedAfter": (now-timedelta(days=7)).isoformat(), "lastUpdatedBefore": now.isoformat()})
    gate = [r for r in rows if r.get("activityName") == "CHECK_TEST_FAILURE"]
    fail = [r for r in rows if r.get("activityName") == "FORCE_TEST_FAILURE"]
    allowed = {"CHECK_TEST_FAILURE", "FORCE_TEST_FAILURE"}
    return (len(gate)==1 and gate[0].get("status")=="Failed" and len(fail)==1
        and fail[0].get("status")=="Failed" and str((fail[0].get("error") or {}).get("errorCode"))=="CDC_TEST_RETRY_001"
        and all(r.get("activityName") in allowed or r.get("status")=="Skipped" for r in rows))


def load_snowflake_key():
    path = Path.home() / '.snowflake/keys/ecommerce_python_key.p8'
    if path.stat().st_mode & 0o077:
        raise RuntimeError('Private key permissions must be restricted (chmod 600)')
    passphrase = get_secret('SNOWFLAKE_PASSPHRASE_SECRET')
    key = serialization.load_pem_private_key(path.read_bytes(), password=passphrase.encode())
    if not isinstance(key, rsa.RSAPrivateKey) or key.key_size < 2048:
        raise RuntimeError('Expected RSA private key of at least 2048 bits')
    return key.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())


def secure_snowflake_connection(private_key):
    if config.get('SNOWFLAKE_USER') != 'ECOMMERCE_PYTHON_SVC' or config.get('SNOWFLAKE_ROLE') != 'ECOMMERCE_PYTHON_ROLE':
        raise RuntimeError('Unexpected Snowflake service identity configuration')
    conn = snowflake.connector.connect(
        account=config['SNOWFLAKE_ACCOUNT'], user=config['SNOWFLAKE_USER'],
        role=config['SNOWFLAKE_ROLE'], warehouse=config['SNOWFLAKE_WAREHOUSE'],
        database=config['SNOWFLAKE_DATABASE'], schema=config['SNOWFLAKE_SCHEMA'],
        authenticator='SNOWFLAKE_JWT', private_key=private_key,
        login_timeout=60, network_timeout=60)
    try:
        with conn.cursor() as cur:
            cur.execute('USE SECONDARY ROLES NONE')
            cur.execute('SELECT CURRENT_USER(), CURRENT_ROLE()')
            if tuple(cur.fetchone()) != ('ECOMMERCE_PYTHON_SVC', 'ECOMMERCE_PYTHON_ROLE'):
                raise RuntimeError('Unexpected Snowflake session identity')
        return conn
    except BaseException:
        conn.close()
        raise


def receipt_exists(batch_id, private_key):
    conn = secure_snowflake_connection(private_key)
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM ECOMMERCE_DB.CDC.BATCH_RECEIPTS WHERE BATCH_ID=%s", (batch_id,))
            return cur.fetchone()[0] != 0
    finally:
        conn.close()


def retry_rows(connection, batch_id):
    with connection.cursor(dictionary=True) as cur:
        cur.execute("SELECT * FROM ecommerce_cdc.cdc_retry_audit WHERE batch_id=%s ORDER BY attempt_number", (batch_id,))
        return cur.fetchall()


def repair_completed_audits(connection):
    with connection.cursor(dictionary=True) as cur:
        cur.execute("""SELECT a.* FROM ecommerce_cdc.cdc_retry_audit a JOIN ecommerce_cdc.cdc_batch_control b ON a.batch_id=b.batch_id AND a.attempt_number=b.retry_count AND a.new_adf_run_id=b.adf_run_id WHERE b.batch_status='SUCCESS' AND a.retry_status IN ('SUBMITTED','RECOVERY_REQUIRED')""")
        rows=cur.fetchall()
    for row in rows:
        call_mysql(connection, "sp_finalize_adf_retry", (row['batch_id'],row['attempt_number'],row['new_adf_run_id'],'SUCCESS',None))


def repair_completed_journals(connection):
    # Only repair journals with a durable VERIFIED receipt checkpoint.
    for path in sorted(REPORT_DIR.glob('BATCH_*_execution.json')):
        report = json.loads(path.read_text(encoding='utf-8'))
        state = report.get('last_successful_state') if report.get('status') == 'RECOVERY_REQUIRED' else report.get('status')
        if state != 'VERIFIED':
            continue
        batch_id = report['batch_id']
        if path.name != f'{batch_id}_execution.json':
            raise RuntimeError('Journal filename mismatch')
        with connection.cursor(dictionary=True) as cur:
            cur.execute('SELECT * FROM ecommerce_cdc.cdc_batch_control WHERE batch_id=%s', (batch_id,))
            batch = cur.fetchone()
            if not batch or batch['batch_status'] != 'SUCCESS':
                continue
            cur.execute("SELECT COUNT(*) AS n, SUM(processing_status='PROCESSED') AS processed FROM ecommerce_cdc.cdc_change_log WHERE batch_id=%s", (batch_id,))
            counts = cur.fetchone()
        manifest = read_manifest(batch_id)
        receipt = report.get('receipt') or {}
        total = batch['total_events']
        if (not batch['adf_run_id'] or batch['adf_run_id'] != report.get('adf_run_id')
            or report.get('sha256') != manifest['sha256']
            or any(manifest[k] != batch[k] for k in ('total_events','insert_events','update_events','delete_events','min_event_id','max_event_id'))
            or counts['n'] != total or counts['processed'] != total
            or report.get('total_events') != total
            or receipt.get('STATUS') != 'VERIFIED' or receipt.get('BATCH_ID') != batch_id
            or receipt.get('RECEIPT_STATUS') != 'SUCCESS' or receipt.get('ACKNOWLEDGEMENT_READY') is not True
            or receipt.get('TOTAL_EVENTS') != total or receipt.get('PROCESSED_EVENTS') != total):
            raise RuntimeError(f'Completed journal evidence mismatch: {batch_id}')
        audits = retry_rows(connection, batch_id)
        if audits or report.get('retry_attempt'):
            if not audits:
                raise RuntimeError('Missing retry audit')
            latest = audits[-1]
            if (latest['retry_status'] != 'SUCCESS' or latest['attempt_number'] != batch['retry_count']
                or latest['attempt_number'] != report.get('retry_attempt')
                or latest['new_adf_run_id'] != batch['adf_run_id'] or latest['file_sha256'] != manifest['sha256']):
                raise RuntimeError('Completed retry audit mismatch')
        report['status'] = 'SUCCESS'
        report.pop('last_successful_state', None)
        report.pop('error_type', None)
        report['journal_repaired_at'] = datetime.now(timezone.utc).isoformat()
        report.setdefault('completed_at', report['journal_repaired_at'])
        save_report(report)
        log(f'Completed journal repaired: {batch_id}')


def verify_snowflake(batch_id, manifest, private_key):
    connection = secure_snowflake_connection(private_key)

    cursor = connection.cursor()

    try:

        cursor.execute("""
            CALL ECOMMERCE_DB.CDC.SP_VERIFY_BATCH_RECEIPT(
                %s, %s
            )
        """, (batch_id, manifest["sha256"]))

        result = cursor.fetchone()[0]

        if isinstance(result, str):
            result = json.loads(result)

        if (
            result.get("STATUS") != "VERIFIED"
            or result.get("BATCH_ID") != batch_id
            or result.get("RECEIPT_STATUS") != "SUCCESS"
            or result.get("ACKNOWLEDGEMENT_READY") is not True
            or result.get("TOTAL_EVENTS") != manifest["total_events"]
            or result.get("PROCESSED_EVENTS") != manifest["total_events"]
        ):
            raise RuntimeError(
                "Snowflake receipt verification failed"
            )

        log("Snowflake Receipt: VERIFIED")

        return result

    finally:
        cursor.close()
        connection.close()


def main():
    print("\n===== CDC MASTER ORCHESTRATOR (RECOVERY V9 - CERTIFICATE + KEY VAULT) =====")
    if any(name.startswith('CDC_TEST_') for name in os.environ):
        raise RuntimeError('Remove CDC_TEST_ environment variables before automation')
    mysql_password = get_secret('MYSQL_PASSWORD_SECRET')
    if '\n' in mysql_password or '\r' in mysql_password:
        raise RuntimeError('MySQL password incompatible with worker stdin protocol')
    connection = mysql_connection(mysql_password)
    report = None
    try:
        repair_completed_audits(connection)
        repair_completed_journals(connection)
        batch = get_active_batch(connection)
        if batch is None:
            with connection.cursor() as cursor:
                cursor.execute("""SELECT COUNT(*) FROM ecommerce_cdc.cdc_change_log
                    WHERE processing_status = 'PENDING' AND batch_id IS NULL""")
                pending = cursor.fetchone()[0]
            if not pending:
                log("NO_PENDING_EVENTS")
                return
            call_mysql(connection, "sp_create_cdc_batch")
            batch = get_active_batch(connection)
            if batch is None:
                raise RuntimeError("Batch creation failed")
        batch_id = batch["batch_id"]
        path = REPORT_DIR / f"{batch_id}_execution.json"
        if path.exists():
            report = json.loads(path.read_text(encoding="utf-8"))
            if report.get("batch_id") != batch_id:
                raise RuntimeError("Report batch mismatch")
        else:
            if batch["batch_status"] == "UPLOADED":
                if batch.get("adf_run_id"):
                    raise RuntimeError("Missing journal with existing run ID; reconcile manually")
                manifest = read_manifest(batch_id)
                for field in ("total_events", "insert_events", "update_events", "delete_events", "min_event_id", "max_event_id"):
                    if manifest[field] != batch[field]:
                        raise RuntimeError(f"Manifest mismatch: {field}")
                from datetime import timedelta
                now = datetime.now(timezone.utc)
                body = {"lastUpdatedAfter": (now - timedelta(days=7)).isoformat(),
                        "lastUpdatedBefore": now.isoformat(),
                        "filters": [{"operand": "PipelineName", "operator": "Equals", "values": [config["AZURE_PIPELINE_NAME"]]}]}
                url = get_adf_base_url() + "/queryPipelineRuns"
                seen = set()
                while True:
                    response = requests.post(url, headers=azure_headers(), params={"api-version": API_VERSION}, json=body, timeout=60)
                    response.raise_for_status()
                    result = response.json()
                    for run in result["value"]:
                        params = run.get("parameters") or {}
                        if params.get("p_batch_id") == batch_id:
                            raise RuntimeError("Existing ADF run found; reconcile manually")
                        if not params.get("p_batch_id"):
                            raise RuntimeError("ADF run parameters unavailable; reconcile manually")
                    token = result.get("continuationToken")
                    if not token:
                        break
                    if token in seen:
                        raise RuntimeError("Repeated ADF continuation token")
                    seen.add(token)
                    body["continuationToken"] = token
                log("ADF history: no matching run in last 7 days")
                log("Confirm this batch was never submitted, receipt is absent, and no other worker or trigger is active.")
                raise RuntimeError("Missing submission journal: manual reconciliation required; unattended recovery refused")
            elif batch["batch_status"] not in ("CREATED", "EXTRACTED"):
                raise RuntimeError("Missing submission journal; manual reconciliation required")
            report = {"batch_id": batch_id, "status": batch["batch_status"],
                      "started_at": datetime.now(timezone.utc).isoformat(), "adf_run_id": None}
            save_report(report)
        state = report.get("last_successful_state") if report["status"] == "RECOVERY_REQUIRED" else report["status"]
        log(f"Batch {batch_id}: database={batch['batch_status']}, journal={state}")
        if batch["batch_status"] == "FAILED":
            raise RuntimeError("FAILED batch requires controlled reconciliation")
        private_key = load_snowflake_key()
        auth_test = secure_snowflake_connection(private_key)
        auth_test.close()
        log("Snowflake service identity: VERIFIED")

        def checkpoint(status):
            report["status"] = status
            report.pop("last_successful_state", None)
            report.pop("error_type", None)
            save_report(report)

        def refresh(expected):
            current = get_active_batch(connection)
            if not current or current["batch_id"] != batch_id or current["batch_status"] != expected:
                raise RuntimeError(f"Expected batch status {expected}")
            return current

        if batch["batch_status"] in ("CREATED", "EXTRACTED"):
            if state not in ("CREATED", "EXTRACTED") or report.get("adf_run_id") or batch.get("adf_run_id"):
                raise RuntimeError("Conflicting journal; manual reconciliation required")
            if batch["batch_status"] == "CREATED":
                run_worker("extract_cdc_batch.py", mysql_password)
                batch = refresh("EXTRACTED")
                checkpoint("EXTRACTED")
            run_worker("upload_cdc_batch.py", mysql_password)
            batch = refresh("UPLOADED")
            checkpoint("UPLOADED")
            state = "UPLOADED"
        if batch["batch_status"] not in ("UPLOADED", "LOADING"):
            raise RuntimeError("Unexpected batch state")
        manifest = read_manifest(batch_id)
        for field in ("total_events", "insert_events", "update_events", "delete_events", "min_event_id", "max_event_id"):
            if manifest[field] != batch[field]:
                raise RuntimeError(f"Manifest mismatch: {field}")
        if report.get("sha256", manifest["sha256"]) != manifest["sha256"]:
            raise RuntimeError("Journal checksum mismatch")
        report.update(total_events=manifest["total_events"], sha256=manifest["sha256"])
        base_url = get_adf_base_url()
        while True:
            audits = retry_rows(connection, batch_id)
            attempt = int(batch["retry_count"])
            latest = audits[-1] if audits else None
            if latest and (latest['attempt_number'] != attempt or latest['file_sha256'] != manifest['sha256']):
                raise RuntimeError("Retry audit mismatch")
            if latest and batch['batch_status']=='UPLOADED' and latest['retry_status']=='PREPARED':
                if report.get('retry_attempt') != attempt:
                    report.update(retry_attempt=attempt, adf_run_id=None, force_failure=False)
                    checkpoint('RETRY_PREPARED')
                    state='RETRY_PREPARED'
            old_ids = {r['previous_adf_run_id'] for r in audits}
            db_run = batch.get('adf_run_id'); journal_run = report.get('adf_run_id')
            if db_run and journal_run and db_run != journal_run:
                raise RuntimeError('Conflicting run IDs')
            run_id = db_run or journal_run
            if not run_id:
                if batch['batch_status'] != 'UPLOADED': raise RuntimeError('Missing run ID')
                if state == 'SUBMITTING':
                    matches = [r for r in history(base_url,batch_id,report['started_at']) if r['runId'] not in old_ids]
                    if len(matches)!=1: raise RuntimeError('Ambiguous submission; do not resubmit')
                    run_id=matches[0]['runId']
                elif state in ('CREATED','EXTRACTED','UPLOADED','RETRY_PREPARED'):
                    if latest:
                        if state!='RETRY_PREPARED' or latest['retry_status']!='PREPARED': raise RuntimeError('Invalid retry state')
                        time.sleep(latest['retry_delay_seconds'])
                        runs=history(base_url,batch_id,report['started_at'])
                        if {r['runId'] for r in runs} != old_ids or any(r['status']!='Failed' for r in runs): raise RuntimeError('Unexpected retry history')
                        if receipt_exists(batch_id,private_key): raise RuntimeError('Receipt appeared; reconcile manually')
                    force = not latest and os.environ.get('CDC_TEST_FORCE_FAILURE')=='1'
                    report['force_failure']=bool(force)
                    checkpoint('SUBMITTING')
                    run_id=trigger_adf(base_url,batch_id,manifest,force)
                    if os.environ.get('CDC_TEST_STOP_AFTER_SUBMIT')=='1': raise SystemExit(75)
                    if latest and os.environ.get('CDC_TEST_STOP_AFTER_RETRY_SUBMIT') == '1':
                        log(f'TEST INTERRUPTION: retry accepted; before saving run ID: {run_id}')
                        raise SystemExit(75)
                else: raise RuntimeError('Unknown submission state')
            run=read_run(base_url,run_id)
            expected={'p_batch_id':batch_id,'p_folder_path':f'cdc/{batch_id}','p_data_file_name':manifest['file_name'],'p_manifest_file_name':f'{batch_id}_manifest.json','p_expected_sha256':manifest['sha256']}
            if run.get('pipelineName')!=config['AZURE_PIPELINE_NAME'] or any(run.get('parameters',{}).get(k)!=v for k,v in expected.items()): raise RuntimeError('ADF identity mismatch')
            report['adf_run_id']=run_id
            checkpoint('SUBMITTED')
            if batch['batch_status']=='UPLOADED':
                call_mysql(connection,'sp_update_batch_status',(batch_id,'LOADING',None,run_id))
                batch=refresh('LOADING')
            if latest:
                call_mysql(connection,'sp_log_retry_submission',(batch_id,attempt,run_id))
            checkpoint('LOADING')
            if os.environ.get('CDC_TEST_STOP_AFTER_LOADING')=='1': raise SystemExit(75)
            status=monitor_adf(base_url,run_id)
            if status=='Succeeded' or receipt_exists(batch_id,private_key):
                break
            if status!='Failed' or not report.get('force_failure') or not controlled_failure(base_url,run_id):
                raise RuntimeError('Failure not proven pre-copy; safe stop')
            runs=history(base_url,batch_id,report['started_at'])
            if {r['runId'] for r in runs} != old_ids | {run_id} or any(r['status']!='Failed' for r in runs): raise RuntimeError('Unexpected ADF history')
            if attempt>=3: raise RuntimeError('Retry limit reached')
            if latest: call_mysql(connection,'sp_finalize_adf_retry',(batch_id,attempt,run_id,'FAILED','Controlled pre-copy failure'))
            call_mysql(connection,'sp_prepare_adf_retry',(batch_id,run_id,manifest['sha256'],'Controlled pre-copy failure','ABSENT'))
            batch=refresh('UPLOADED')
            state='LOADING'
            log('Retry prepared; original files retained')
            if os.environ.get("CDC_TEST_STOP_AFTER_RETRY_PREPARE") == "1":
                log("TEST INTERRUPTION: retry committed; before retry journal and submission")
                raise SystemExit(75)
        report["receipt"] = verify_snowflake(batch_id, manifest, private_key)
        checkpoint("VERIFIED")
        if os.environ.get("CDC_TEST_STOP_BEFORE_ACK") == "1":
            log(f"TEST INTERRUPTION BEFORE ACK: batch={batch_id}, run_id={run_id}")
            log("VERIFIED checkpoint saved; MySQL acknowledgement not executed")
            raise SystemExit(75)
        call_mysql(connection, "sp_acknowledge_cdc_batch", (batch_id,))
        with connection.cursor() as cursor:
            cursor.execute("SELECT batch_status FROM ecommerce_cdc.cdc_batch_control WHERE batch_id=%s", (batch_id,))
            if cursor.fetchone() != ("SUCCESS",):
                raise RuntimeError("Acknowledgement failed")
            cursor.execute("SELECT COUNT(*) FROM ecommerce_cdc.cdc_change_log WHERE batch_id=%s AND processing_status='PROCESSED'", (batch_id,))
            if cursor.fetchone()[0] != manifest["total_events"]:
                raise RuntimeError("Processed count mismatch")
        if latest and os.environ.get('CDC_TEST_STOP_AFTER_RETRY_ACK') == '1':
            log(f'TEST INTERRUPTION: MySQL acknowledged; before retry audit finalization: {batch_id}')
            raise SystemExit(75)
        if latest:
            call_mysql(connection,'sp_finalize_adf_retry',(batch_id,attempt,run_id,'SUCCESS',None))
        report["completed_at"] = datetime.now(timezone.utc).isoformat()
        checkpoint("SUCCESS")
        log("MySQL Acknowledgement: SUCCESS")
        print(json.dumps(report, indent=4))
        print("CDC MASTER ORCHESTRATOR: SUCCESS")
    except Exception as error:
        if report is not None:
            if report["status"] != "RECOVERY_REQUIRED":
                report["last_successful_state"] = report["status"]
            report["status"] = "RECOVERY_REQUIRED"
            report["error_type"] = type(error).__name__
            save_report(report)
        log(f"Execution stopped: {type(error).__name__}: {error if isinstance(error, RuntimeError) else 'Inspect batch and journal'}")
        raise
    finally:
        connection.close()


if __name__ == "__main__":

    lock_path = BASE_DIR / ".orchestrator.lock"

    with lock_path.open("a") as lock_file:

        try:
            fcntl.flock(
                lock_file,
                fcntl.LOCK_EX | fcntl.LOCK_NB
            )

        except BlockingIOError:
            print("Another orchestrator is running")
            raise SystemExit(1)

        try:
            main()

        except Exception as error:
            print(
                "CDC MASTER ORCHESTRATOR: FAILED",
                type(error).__name__
            )
            raise SystemExit(1)
