
import os
import getpass
from pathlib import Path

import snowflake.connector
from dotenv import load_dotenv
from cryptography.hazmat.primitives import serialization


PROJECT_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(PROJECT_ROOT / "incremental/config/.env")

PRIVATE_KEY_PATH = (
    Path.home()
    / ".snowflake"
    / "keys"
    / "ecommerce_python_key.p8"
)

connection = None
cursor = None

try:
    print("===== SNOWFLAKE KEY-PAIR TEST =====")

    if not PRIVATE_KEY_PATH.is_file():
        raise FileNotFoundError("Private key file not found.")

    if not os.getenv("SNOWFLAKE_ACCOUNT"):
        raise ValueError("SNOWFLAKE_ACCOUNT is missing.")

    passphrase = getpass.getpass(
        "Enter RSA private key passphrase: "
    )

    with PRIVATE_KEY_PATH.open("rb") as key_file:
        private_key = serialization.load_pem_private_key(
            key_file.read(),
            password=passphrase.encode()
        )

    private_key_bytes = private_key.private_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption()
    )

    print("Private key loaded: SUCCESS")

    connection = snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user="ECOMMERCE_PYTHON_SVC",
        role="ECOMMERCE_PYTHON_ROLE",
        authenticator="SNOWFLAKE_JWT",
        private_key=private_key_bytes,
        warehouse="ECOMMERCE_WH",
        database="ECOMMERCE_DB",
        schema="CDC",
        login_timeout=60
    )

    print("Key-pair authentication: SUCCESS")

    cursor = connection.cursor()

    cursor.execute("USE SECONDARY ROLES NONE")

    cursor.execute("""
        SELECT
            CURRENT_USER(),
            CURRENT_ROLE(),
            CURRENT_WAREHOUSE(),
            CURRENT_DATABASE(),
            CURRENT_SCHEMA()
    """)

    user, role, warehouse, database, schema = cursor.fetchone()

    print("\n===== SESSION DETAILS =====")
    print("User:", user)
    print("Role:", role)
    print("Warehouse:", warehouse)
    print("Database:", database)
    print("Schema:", schema)

    assert user == "ECOMMERCE_PYTHON_SVC"
    assert role == "ECOMMERCE_PYTHON_ROLE"

    cursor.execute("""
        SELECT COUNT(*)
        FROM ECOMMERCE_DB.CDC.BATCH_RECEIPTS
        WHERE BATCH_STATUS = 'SUCCESS'
    """)

    receipt_count = cursor.fetchone()[0]

    print("\n===== CDC VERIFICATION =====")
    print("Successful batch receipts:", receipt_count)

    cursor.execute("""
        SELECT COUNT(*)
        FROM ECOMMERCE_DB.CDC.PARSED_EVENTS
        WHERE PROCESSING_STATUS = 'PROCESSED'
    """)

    event_count = cursor.fetchone()[0]

    print("Processed CDC events:", event_count)

    assert receipt_count == 23, "Unexpected receipt count"
    assert event_count == 42, "Unexpected event count"

    print("\n===== FINAL RESULT =====")
    print("KEY-PAIR CONNECTION TEST: PASS")

except Exception as error:
    print("\nKEY-PAIR CONNECTION TEST: FAILED")
    print("Error:", error)
    raise SystemExit(1)

finally:
    if cursor is not None:
        cursor.close()

    if connection is not None:
        connection.close()
        print("Snowflake connection closed.")
