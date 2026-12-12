import os as portfolio_os
from pathlib import Path as PortfolioPath
import json
import subprocess
from pathlib import Path

from dotenv import dotenv_values

BASE_DIR = Path(__file__).resolve().parent
config = dotenv_values(BASE_DIR / "config" / ".env")

AZ_CLI = (
    portfolio_os.environ.get("AZ_CLI", "az")
)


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
        raise RuntimeError(result.stderr.strip())

    return json.loads(result.stdout)


try:
    print("===== ADF CONNECTION TEST =====")

    account = run_azure_cli("account show")
    subscription_id = account["id"]

    print("Azure Authentication: SUCCESS")

    resource_group = config["AZURE_RESOURCE_GROUP"]
    factory_name = config["AZURE_DATA_FACTORY"]
    pipeline_name = config["AZURE_PIPELINE_NAME"]

    url = (
        "https://management.azure.com"
        f"/subscriptions/{subscription_id}"
        f"/resourceGroups/{resource_group}"
        "/providers/Microsoft.DataFactory"
        f"/factories/{factory_name}"
        f"/pipelines/{pipeline_name}"
        "?api-version=2018-06-01"
    )

    pipeline = run_azure_cli(
        f' rest --method get --url "{url}"'
    )

    print("ADF API Connection: SUCCESS")
    print("Resource Group:", resource_group)
    print("Data Factory:", factory_name)
    print("Pipeline:", pipeline["name"])

    properties = pipeline["properties"]
    activities = properties.get("activities", [])
    parameters = properties.get("parameters", {})

    print("Total Activities:", len(activities))
    print("Total Parameters:", len(parameters))

    print("\n===== PIPELINE ACTIVITIES =====")

    for activity in activities:
        print(activity["name"])

    print("\n===== PIPELINE PARAMETERS =====")

    for parameter in parameters:
        print(parameter)

    print("\nADF CONNECTION TEST: PASS")

except Exception as error:
    print("ADF CONNECTION TEST: FAILED")
    print("Error:", error)
    raise SystemExit(1)
