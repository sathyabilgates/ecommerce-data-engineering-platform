import os as portfolio_os
import snowflake.connector
from pathlib import Path
from getpass import getpass
from cryptography.hazmat.primitives import serialization
from snowflake.connector.errors import ProgrammingError

KEY_PATH = (
    Path.home()
    / ".snowflake"
    / "ecommerce_powerbi"
    / "powerbi_private_key.p8"
)

ACCOUNT = portfolio_os.environ["SNOWFLAKE_ACCOUNT"]
USER = "ECOMMERCE_POWERBI_SVC"
ROLE = "ECOMMERCE_BI_ROLE"
WAREHOUSE = "ECOMMERCE_BI_WH"
DATABASE = "ECOMMERCE_DB"
SCHEMA = "REPORTING"

passed = 0
failed = 0
conn = None
cursor = None

print("\n===== POWER BI SERVICE USER TEST =====\n")

try:
    passphrase = getpass("Enter private key passphrase: ")

    with open(KEY_PATH, "rb") as key_file:
        private_key = serialization.load_pem_private_key(
            key_file.read(),
            password=passphrase.encode()
        )

    del passphrase

    private_key_bytes = private_key.private_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption()
    )

    conn = snowflake.connector.connect(
        account=ACCOUNT,
        user=USER,
        private_key=private_key_bytes,
        authenticator="SNOWFLAKE_JWT",
        role=ROLE,
        warehouse=WAREHOUSE,
        database=DATABASE,
        schema=SCHEMA,
        login_timeout=30,
        network_timeout=60
    )

    cursor = conn.cursor()

    print("[PASS] KeyPair authentication")
    passed += 1

    cursor.execute("USE SECONDARY ROLES NONE")

    cursor.execute("""
        SELECT CURRENT_USER(),
               CURRENT_ROLE(),
               CURRENT_WAREHOUSE(),
               CURRENT_DATABASE(),
               CURRENT_SCHEMA()
    """)

    actual = cursor.fetchone()

    expected = (
        USER,
        ROLE,
        WAREHOUSE,
        DATABASE,
        SCHEMA
    )

    print("\nSession details:", actual)

    if actual == expected:
        print("[PASS] Session configuration")
        passed += 1
    else:
        print("[FAIL] Session configuration")
        failed += 1

    views = [
        "DIM_CUSTOMER",
        "DIM_PRODUCT",
        "DIM_DATE",
        "DIM_ORDER_STATUS",
        "DIM_PAYMENT_METHOD",
        "DIM_PAYMENT_STATUS",
        "DIM_DELIVERY_STATUS",
        "DIM_COURIER",
        "FACT_ORDERS",
        "FACT_SALES",
        "FACT_PAYMENTS",
        "FACT_DELIVERY"
    ]

    print("\n===== REPORTING ACCESS TEST =====")

    for view in views:
        try:
            cursor.execute(
                f"SELECT COUNT(*) "
                f"FROM ECOMMERCE_DB.REPORTING.{view}"
            )

            count = cursor.fetchone()[0]

            print(f"[PASS] {view}: {count} rows")
            passed += 1

        except Exception as exc:
            print(f"[FAIL] {view}: {exc}")
            failed += 1

    restricted_queries = {
        "Processed customers":
            "SELECT * FROM ECOMMERCE_DB.PROCESSED.CUSTOMERS LIMIT 1",

        "Curated customer":
            "SELECT * FROM ECOMMERCE_DB.CURATED.DIM_CUSTOMER LIMIT 1",

        "CDC events":
            "SELECT * FROM ECOMMERCE_DB.CDC.PARSED_EVENTS LIMIT 1",

        "Orchestration audit":
            "SELECT * FROM ECOMMERCE_DB.ORCHESTRATION.CURATED_RUN_AUDIT LIMIT 1"
    }

    print("\n===== RESTRICTED ACCESS TEST =====")

    for name, query in restricted_queries.items():
        try:
            cursor.execute(query)

            print(f"[FAIL] {name}: Unexpected access")
            failed += 1

        except ProgrammingError as exc:
            message = str(exc).lower()

            if (
                "not authorized" in message
                or "insufficient privileges" in message
                or "access control error" in message
            ):
                print(f"[PASS] {name}: Access denied")
                passed += 1
            else:
                print(f"[FAIL] {name}: {exc}")
                failed += 1

    print("\n===== FINAL TEST SUMMARY =====")
    print(f"Passed : {passed}")
    print(f"Failed : {failed}")
    print(f"Total  : {passed + failed}")

    if failed == 0 and passed == 18:
        print("STATUS : ALL TESTS PASSED")
    else:
        print("STATUS : REVIEW REQUIRED")

except Exception as exc:
    print(f"\n[ERROR] {exc}")
    failed += 1

finally:
    if cursor is not None:
        cursor.close()

    if conn is not None:
        conn.close()

    print("\nSnowflake connection closed.")

raise SystemExit(1 if failed or passed != 18 else 0)
