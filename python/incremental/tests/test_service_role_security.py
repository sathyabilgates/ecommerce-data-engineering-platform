
from pathlib import Path
import sys
import getpass

import snowflake.connector
from snowflake.connector.errors import ProgrammingError

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from dotenv import dotenv_values


ROOT = Path(__file__).resolve().parents[1]

config = dotenv_values(ROOT / "config" / ".env")

KEY_PATH = (
    Path.home()
    / ".snowflake"
    / "keys"
    / "ecommerce_python_key.p8"
)

EXPECTED_USER = "ECOMMERCE_PYTHON_SVC"
EXPECTED_ROLE = "ECOMMERCE_PYTHON_ROLE"

if config.get("SNOWFLAKE_USER") != EXPECTED_USER:
    sys.exit("ERROR: Unexpected Snowflake user")

if config.get("SNOWFLAKE_ROLE") != EXPECTED_ROLE:
    sys.exit("ERROR: Unexpected Snowflake role")

if KEY_PATH.stat().st_mode & 0o077:
    sys.exit("ERROR: Insecure private key permissions")

passphrase = getpass.getpass(
    "Python RSA key passphrase: "
)

private_key = serialization.load_pem_private_key(
    KEY_PATH.read_bytes(),
    password=passphrase.encode()
)

if (
    not isinstance(private_key, rsa.RSAPrivateKey)
    or private_key.key_size < 2048
):
    sys.exit("ERROR: Invalid RSA private key")

key_der = private_key.private_bytes(
    encoding=serialization.Encoding.DER,
    format=serialization.PrivateFormat.PKCS8,
    encryption_algorithm=serialization.NoEncryption()
)

connection = snowflake.connector.connect(
    account=config["SNOWFLAKE_ACCOUNT"],
    user=EXPECTED_USER,
    role=EXPECTED_ROLE,
    warehouse=config["SNOWFLAKE_WAREHOUSE"],
    database="ECOMMERCE_DB",
    schema="CDC",
    authenticator="SNOWFLAKE_JWT",
    private_key=key_der,
    autocommit=False
)

passed = 0
failed = 0

try:
    cursor = connection.cursor()

    cursor.execute("USE SECONDARY ROLES NONE")

    cursor.execute(
        "SELECT CURRENT_USER(), CURRENT_ROLE()"
    )

    user, role = cursor.fetchone()

    print("\n===== SERVICE ROLE SECURITY TEST =====")
    print("User:", user)
    print("Role:", role)

    if (user, role) != (
        EXPECTED_USER, EXPECTED_ROLE
    ):
        sys.exit("ERROR: Service identity mismatch")

    tests = [
        (
            "Read CDC receipts",
            """
            SELECT COUNT(*)
            FROM ECOMMERCE_DB.CDC.BATCH_RECEIPTS
            """,
            True
        ),
        (
            "Read CDC manifest",
            """
            SELECT COUNT(*)
            FROM ECOMMERCE_DB.CDC.BATCH_MANIFEST
            """,
            True
        ),
        (
            "Read parsed events",
            """
            SELECT COUNT(*)
            FROM ECOMMERCE_DB.CDC.PARSED_EVENTS
            """,
            True
        ),
        (
            "Unauthorized product read",
            """
            SELECT PRODUCT_ID
            FROM ECOMMERCE_DB.PROCESSED.PRODUCTS
            LIMIT 1
            """,
            False
        ),
        (
            "Unauthorized product update",
            """
            UPDATE ECOMMERCE_DB.PROCESSED.PRODUCTS
            SET STOCK_QUANTITY = STOCK_QUANTITY
            WHERE 1 = 0
            """,
            False
        ),
        (
            "Unauthorized product delete",
            """
            DELETE FROM
                ECOMMERCE_DB.PROCESSED.PRODUCTS
            WHERE 1 = 0
            """,
            False
        ),
        (
            "Unauthorized receipt update",
            """
            UPDATE ECOMMERCE_DB.CDC.BATCH_RECEIPTS
            SET BATCH_STATUS = BATCH_STATUS
            WHERE 1 = 0
            """,
            False
        ),
        (
            "Unauthorized ACCOUNTADMIN role",
            "USE ROLE ACCOUNTADMIN",
            False
        )
    ]

    for name, sql, should_allow in tests:
        try:
            cursor.execute(sql)

            if should_allow:
                print(f"[PASS] {name}: ALLOWED")
                passed += 1
            else:
                print(f"[FAIL] {name}: UNEXPECTED ACCESS")
                failed += 1

                if name == "Unauthorized ACCOUNTADMIN role":
                    cursor.execute(
                        "USE ROLE ECOMMERCE_PYTHON_ROLE"
                    )
                    cursor.execute(
                        "USE SECONDARY ROLES NONE"
                    )

        except ProgrammingError as error:
            message = str(error).lower()

            access_denied = any(
                phrase in message
                for phrase in (
                    "insufficient privileges",
                    "not authorized",
                    "access control",
                    "not granted"
                )
            )

            if not should_allow and access_denied:
                print(f"[PASS] {name}: DENIED")
                passed += 1
            else:
                print(f"[FAIL] {name}: {error}")
                failed += 1

        finally:
            connection.rollback()

    print("\n===== SECURITY TEST SUMMARY =====")
    print("Passed:", passed)
    print("Failed:", failed)
    print("Total:", passed + failed)

finally:
    connection.close()

sys.exit(0 if failed == 0 else 1)
