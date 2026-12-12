import os as portfolio_os
from pathlib import Path as PortfolioPath
import os
import sys
import time
import uuid
import json
from pathlib import Path
import requests

from datetime import datetime, timezone
from azure_auth import automation_config, get_credential

os.umask(0o077)

RESOURCE_GROUP = portfolio_os.environ["AZURE_RESOURCE_GROUP"]
FACTORY_NAME = portfolio_os.environ["AZURE_DATA_FACTORY"]
PIPELINE_NAME = "PL_ECOMMERCE_CURATED_INCREMENTAL"

SUBMISSION_MARKER = (
    Path(__file__).resolve().parent
    / "automation"
    / ".curated_submission.json"
)

API_VERSION = "2018-06-01"

POLL_INTERVAL = 15
MAX_WAIT_SECONDS = 7200

ACTIVE_STATES = {
    "Queued",
    "InProgress",
    "Canceling"
}

TERMINAL_STATES = {
    "Succeeded",
    "Failed",
    "Cancelled"
}


def log(message):

    now = datetime.now(timezone.utc).isoformat()

    print(f"[{now}] {message}", flush=True)



def create_submission_marker():

    payload = {
        "pipeline_name": PIPELINE_NAME,
        "state": "SUBMITTING",
        "run_id": None,
        "created_at": datetime.now(
            timezone.utc
        ).isoformat()
    }

    try:
        with SUBMISSION_MARKER.open("x") as handle:
            json.dump(payload, handle, indent=2)
            handle.flush()
            os.fsync(handle.fileno())

    except FileExistsError:
        raise RuntimeError(
            "Unresolved curated submission marker exists. "
            "Manual recovery required."
        )

    log("Submission marker created")


def save_confirmed_run(run_id):

    payload = json.loads(
        SUBMISSION_MARKER.read_text()
    )

    payload["state"] = "SUBMITTED"
    payload["run_id"] = run_id

    payload["updated_at"] = datetime.now(
        timezone.utc
    ).isoformat()

    temp_path = SUBMISSION_MARKER.with_name(
        SUBMISSION_MARKER.name + "." + uuid.uuid4().hex
    )

    with temp_path.open("x") as handle:
        json.dump(payload, handle, indent=2)
        handle.flush()
        os.fsync(handle.fileno())

    os.replace(temp_path, SUBMISSION_MARKER)

    log("Confirmed ADF run ID persisted")


def clear_submission_marker():

    SUBMISSION_MARKER.unlink()

    log("Submission marker cleared")


def azure_headers():

    token = get_credential().get_token(
        "https://management.azure.com/.default"
    ).token

    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }


def get_base_url():

    config = automation_config()

    subscription_id = config[
        "AZURE_SUBSCRIPTION_ID"
    ]

    return (
        "https://management.azure.com"
        f"/subscriptions/{subscription_id}"
        f"/resourceGroups/{RESOURCE_GROUP}"
        "/providers/Microsoft.DataFactory"
        f"/factories/{FACTORY_NAME}"
    )


def read_run(base_url, run_id):

    url = (
        f"{base_url}/pipelineruns/{run_id}"
        f"?api-version={API_VERSION}"
    )

    for attempt in range(1, 4):

        try:

            response = requests.get(
                url,
                headers=azure_headers(),
                timeout=(10, 30)
            )

            if response.status_code not in (
                429, 500, 502, 503, 504
            ):
                response.raise_for_status()
                return response.json()

        except (
            requests.ConnectionError,
            requests.Timeout
        ):

            if attempt == 3:
                raise

        if attempt < 3:
            time.sleep(attempt * 10)

    raise RuntimeError(
        "Unable to read curated pipeline status"
    )


def check_active_runs(base_url):

    url = (
        f"{base_url}/queryPipelineRuns"
        f"?api-version={API_VERSION}"
    )

    now = datetime.now(timezone.utc)

    from datetime import timedelta

    body = {
        "lastUpdatedAfter": (
            now - timedelta(days=7)
        ).isoformat(),

        "lastUpdatedBefore": now.isoformat(),

        "filters": [
            {
                "operand": "PipelineName",
                "operator": "Equals",
                "values": [PIPELINE_NAME]
            }
        ]
    }

    while True:

        response = requests.post(
            url,
            headers=azure_headers(),
            json=body,
            timeout=(10, 30)
        )

        response.raise_for_status()

        result = response.json()

        for run in result.get("value", []):

            if run.get("status") in ACTIVE_STATES:

                log(
                    "Existing active curated run: "
                    + str(run.get("runId"))
                )

                raise RuntimeError(
                    "Curated pipeline already active"
                )

        continuation = result.get(
            "continuationToken"
        )

        if not continuation:
            break

        body["continuationToken"] = continuation


def trigger_pipeline(base_url):

    url = (
        f"{base_url}/pipelines/{PIPELINE_NAME}"
        f"/createRun?api-version={API_VERSION}"
    )

    log(f"Submitting pipeline: {PIPELINE_NAME}")

    # Never automatically retry a submission POST.
    # A timeout could mean Azure accepted the run.

    try:

        response = requests.post(
            url,
            headers=azure_headers(),
            json={},
            timeout=(10, 60)
        )

        response.raise_for_status()

        run_id = response.json()["runId"]

        uuid.UUID(run_id)

    except Exception:

        log(
            "Submission could not be confirmed. "
            "Check ADF Monitor before rerunning."
        )

        raise

    log(f"CURATED_RUN_ID: {run_id}")

    return run_id


def monitor_pipeline(base_url, run_id):

    deadline = (
        time.monotonic() + MAX_WAIT_SECONDS
    )

    previous_status = None

    while time.monotonic() < deadline:

        run = read_run(base_url, run_id)

        if run.get("pipelineName") != PIPELINE_NAME:

            raise RuntimeError(
                "ADF pipeline identity mismatch"
            )

        status = run.get("status")

        if status != previous_status:

            log(f"ADF status: {status}")

            previous_status = status

        if status in TERMINAL_STATES:

            return status

        if status not in ACTIVE_STATES:

            raise RuntimeError(
                f"Unexpected ADF status: {status}"
            )

        time.sleep(POLL_INTERVAL)

    raise RuntimeError(
        "Monitoring timeout. "
        "Inspect existing run in ADF Monitor."
    )


def main():

    log("===== CURATED PIPELINE AUTOMATION =====")

    if SUBMISSION_MARKER.exists():

        raise RuntimeError(
            "Unresolved curated submission marker exists. "
            "Manual recovery required."
        )

    base_url = get_base_url()

    check_active_runs(base_url)

    create_submission_marker()

    run_id = trigger_pipeline(base_url)

    save_confirmed_run(run_id)

    status = monitor_pipeline(
        base_url,
        run_id
    )

    log(f"Final ADF status: {status}")

    clear_submission_marker()

    if status != "Succeeded":

        log("CURATED PIPELINE: FAILED")

        return 1

    log("CURATED PIPELINE: SUCCESS")

    return 0


if __name__ == "__main__":

    try:

        sys.exit(main())

    except Exception as error:

        log(
            "CURATED PIPELINE: FAILED - "
            + type(error).__name__
        )

        if isinstance(error, RuntimeError):

            log(str(error))

        sys.exit(1)
