import os as portfolio_os
from pathlib import Path as PortfolioPath
import json
import time
import subprocess
from pathlib import Path
from urllib.parse import quote

import requests
from dotenv import dotenv_values

BASE_DIR = Path(__file__).resolve().parent

config = dotenv_values(
    BASE_DIR / "config" / ".env"
)

AZ_CLI = (
    portfolio_os.environ.get("AZ_CLI", "az")
)

BATCH_ID = "BATCH_69eaa41b-f19a-11f1-bc98-00155de0afcc"

API_VERSION = "2018-06-01"


def run_azure_cli(arguments):

    command = (
        f'& "{AZ_CLI}" {arguments}'
        ' --output json --only-show-errors'
    )

    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-Command",
            command
        ],
        cwd="/mnt/c",
        capture_output=True,
        text=True,
        timeout=120
    )

    if result.returncode != 0:
        raise RuntimeError("Azure CLI command failed")

    return json.loads(result.stdout)


def get_headers():

    token = run_azure_cli(
        "account get-access-token "
        "--resource https://management.azure.com/"
    )

    return {
        "Authorization": f"Bearer {token['accessToken']}",
        "Content-Type": "application/json"
    }


def main():

    print("===== ADF PIPELINE EXECUTION TEST =====")

    account = run_azure_cli("account show")

    subscription_id = account["id"]

    resource_group = config["AZURE_RESOURCE_GROUP"]
    factory_name = config["AZURE_DATA_FACTORY"]
    pipeline_name = config["AZURE_PIPELINE_NAME"]

    base_url = (
        "https://management.azure.com"
        f"/subscriptions/{subscription_id}"
        f"/resourceGroups/{resource_group}"
        "/providers/Microsoft.DataFactory"
        f"/factories/{factory_name}"
    )

    print("Azure Authentication: SUCCESS")

    manifest_path = (
        BASE_DIR / "manifests" /
        f"{BATCH_ID}_manifest.json"
    )

    with manifest_path.open(
        "r", encoding="utf-8"
    ) as file:
        manifest = json.load(file)

    if manifest["batch_id"] != BATCH_ID:
        raise RuntimeError("Manifest batch ID mismatch")

    parameters = {
        "p_batch_id": BATCH_ID,
        "p_folder_path": f"cdc/{BATCH_ID}",
        "p_data_file_name": manifest["file_name"],
        "p_manifest_file_name":
            f"{BATCH_ID}_manifest.json",
        "p_expected_sha256": manifest["sha256"]
    }

    print("Batch ID:", BATCH_ID)
    print("Manifest Validation: PASS")

    headers = get_headers()

    trigger_url = (
        f"{base_url}/pipelines/"
        f"{quote(pipeline_name, safe='')}/createRun"
    )

    print("\nTriggering ADF pipeline...")

    response = requests.post(
        trigger_url,
        headers=headers,
        params={"api-version": API_VERSION},
        json=parameters,
        timeout=60
    )

    response.raise_for_status()

    run_id = response.json()["runId"]

    print("Pipeline Trigger: SUCCESS")
    print("ADF Run ID:", run_id)

    report_path = (
        BASE_DIR / "reports" /
        f"adf_run_{run_id}.json"
    )

    report_path.parent.mkdir(
        parents=True, exist_ok=True
    )

    report = {
        "batch_id": BATCH_ID,
        "run_id": run_id,
        "pipeline_name": pipeline_name,
        "status": "SUBMITTED"
    }

    report_path.write_text(
        json.dumps(report, indent=4),
        encoding="utf-8"
    )

    status_url = (
        f"{base_url}/pipelineruns/{run_id}"
    )

    poll_interval = int(
        config.get("ADF_POLL_INTERVAL", 15)
    )

    timeout_seconds = int(
        config.get("ADF_TIMEOUT_SECONDS", 1800)
    )

    start_time = time.monotonic()

    print("\n===== PIPELINE MONITORING =====")

    while True:

        response = requests.get(
            status_url,
            headers=headers,
            params={"api-version": API_VERSION},
            timeout=60
        )

        response.raise_for_status()

        result = response.json()
        status = result["status"]

        elapsed = int(
            time.monotonic() - start_time
        )

        print(
            f"Status: {status} | "
            f"Elapsed: {elapsed} seconds",
            flush=True
        )

        report["status"] = status
        report["elapsed_seconds"] = elapsed

        report_path.write_text(
            json.dumps(report, indent=4),
            encoding="utf-8"
        )

        if status == "Succeeded":

            print("\nADF PIPELINE EXECUTION: PASS")
            print("Report:", report_path)
            break

        if status in ("Failed", "Cancelled"):

            print("Error:", result.get("message"))
            raise RuntimeError(
                f"Pipeline ended with {status}"
            )

        if elapsed >= timeout_seconds:

            raise TimeoutError(
                "Monitoring timeout. "
                "Check existing ADF Run ID "
                "before triggering again."
            )

        time.sleep(poll_interval)


if __name__ == "__main__":

    try:
        main()

    except Exception as error:
        print("\nADF PIPELINE EXECUTION: FAILED")
        print("Error:", error)
        raise SystemExit(1)
