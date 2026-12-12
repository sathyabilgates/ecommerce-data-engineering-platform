import csv
import mysql.connector
from pathlib import Path
from getpass import getpass

output_dir = Path(__file__).resolve().parent / "key_mapping"
output_dir.mkdir(parents=True, exist_ok=True)

conn = mysql.connector.connect(
    host="localhost",
    user="ecommerce_user",
    password=getpass("MySQL Password: "),
    database="ecommerce_db"
)

cursor = conn.cursor()

queries = {
    "order_items_key_mapping": """
        SELECT order_item_id, order_id, product_id
        FROM order_items
        WHERE order_id NOT IN (1, 2)
        ORDER BY order_item_id
    """,

    "payments_key_mapping": """
        SELECT payment_id, order_id
        FROM payments
        WHERE order_id NOT IN (1, 2)
        ORDER BY payment_id
    """,

    "delivery_key_mapping": """
        SELECT delivery_id, order_id
        FROM delivery
        WHERE order_id NOT IN (1, 2)
        ORDER BY delivery_id
    """
}

try:
    conn.start_transaction(
        isolation_level="REPEATABLE READ",
        consistent_snapshot=True,
        readonly=True
    )

    for file_name, query in queries.items():

        cursor.execute(query)

        rows = cursor.fetchall()

        columns = [
            col[0] for col in cursor.description
        ]

        file_path = output_dir / f"{file_name}.csv"

        with open(file_path, "w", newline="",
                  encoding="utf-8") as file:

            writer = csv.writer(file)
            writer.writerow(columns)
            writer.writerows(rows)

        print(f"{file_name}: {len(rows)} records")

    conn.commit()

    print("\nKey mapping export completed!")
    print(f"Output directory: {output_dir}")

finally:
    cursor.close()
    conn.close()
