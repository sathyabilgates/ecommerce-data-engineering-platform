import pandas as pd

checks = [
    ("customers", "customer_id", [1, 2, 3]),
    ("products", "product_id", [1, 2, 3]),
    ("orders", "order_id", [1, 2]),
    ("order_items", "order_id", [1, 2]),
    ("payments", "order_id", [1, 2]),
    ("delivery", "order_id", [1, 2])
]

print("\n===== SAMPLE DATA VERIFICATION =====\n")

for table, column, ids in checks:

    df = pd.read_csv(f"output/{table}.csv")

    sample = df[df[column].isin(ids)]

    print(f"{table.upper()}:")
    print(f"  Total CSV Records: {len(df)}")
    print(f"  Sample Records Found: {len(sample)}")
    print()
