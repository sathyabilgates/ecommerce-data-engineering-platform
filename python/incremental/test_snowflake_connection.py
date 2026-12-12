import json
from pathlib import Path
from getpass import getpass

import snowflake.connector
from dotenv import dotenv_values

BASE_DIR = Path(__file__).resolve().parent

config = dotenv_values(
    BASE_DIR / "config" / ".env"
)

connection = None
cursor = None

try:
    print("===== SNOWFLAKE CONNECTION TEST =====")

    password = getpass("Snowflake Password: ")

    connection = snowflake.connector.connect(
        account=config["SNOWFLAKE_ACCOUNT"],
        user=config["SNOWFLAKE_USER"],
        password=password,
        role=config["SNOWFLAKE_ROLE"],
        warehouse=config["SNOWFLAKE_WAREHOUSE"],
        database=config["SNOWFLAKE_DATABASE"],
        schema=config["SNOWFLAKE_SCHEMA"],
        login_timeout=60,
        network_timeout=60
    )

    cursor = connection.cursor()

    print("Snowflake Connection: SUCCESS")

    cursor.execute("""
        SELECT
            CURRENT_USER(),
            CURRENT_ROLE(),
            CURRENT_WAREHOUSE(),
            CURRENT_DATABASE(),
            CURRENT_SCHEMA()
    """)

    row = cursor.fetchone()

    print("User:", row[0])
    print("Role:", row[1])
    print("Warehouse:", row[2])
    print("Database:", row[3])
    print("Schema:", row[4])

    print("\n===== CDC RECEIPT TEST =====")

    cursor.execute("""
        SELECT COUNT(*)
        FROM ECOMMERCE_DB.CDC.BATCH_RECEIPTS
        WHERE BATCH_STATUS = 'SUCCESS'
    """)

    print("Successful Batches:", cursor.fetchone()[0])

    batch_id = (
        "BATCH_69eaa41b-f19a-11f1-bc98-00155de0afcc"
    )

    sha256 = (
        "b2603440170d83d3dbec84d233058b59b"
        "1e1bcbd6cd64cbbb3898de9d2d90dd1"
    )

    cursor.execute("""
        CALL ECOMMERCE_DB.CDC.SP_VERIFY_BATCH_RECEIPT(
            %s, %s
        )
    """, (batch_id, sha256))

    result = cursor.fetchone()[0]

    if isinstance(result, str):
        result = json.loads(result)

    print(json.dumps(result, indent=4))

    if (
        result.get("STATUS") != "VERIFIED"
        or result.get("ACKNOWLEDGEMENT_READY") is not True
        or result.get("BATCH_ID") != batch_id
    ):
        raise RuntimeError("Batch receipt verification failed")

    print("\nSNOWFLAKE CONNECTION TEST: PASS")

except Exception as error:
    print("\nSNOWFLAKE CONNECTION TEST: FAILED")
    print("Error:", error)
    raise SystemExit(1)

finally:
    if cursor is not None:
        cursor.close()

    if connection is not None:
        connection.close()

    print("Snowflake Connection Closed")
