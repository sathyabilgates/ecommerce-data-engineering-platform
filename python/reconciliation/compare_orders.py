import pandas as pd

# Read current MySQL data
mysql = pd.read_csv(
    "reconciliation/mysql_orders.tsv",
    sep="\t"
)

# Read original CSV data
csv = pd.read_csv("output/orders.csv")

# Compare using order_id
merged = mysql.merge(
    csv[["order_id", "total_amount"]],
    on="order_id",
    how="outer",
    suffixes=("_mysql", "_csv"),
    indicator=True,
    validate="one_to_one"
)

# Identify new records
new_records = merged[
    merged["_merge"] == "left_only"
]

# Identify missing records
missing_records = merged[
    merged["_merge"] == "right_only"
]

# Calculate amount difference
merged["difference"] = (
    merged["total_amount_mysql"] -
    merged["total_amount_csv"]
).round(2)

# Identify modified records
modified_records = merged[
    (merged["_merge"] == "both") &
    (merged["difference"] != 0)
]

# Display results
print("\n===== RECONCILIATION REPORT =====")

print("\nNew Records:", len(new_records))
print(new_records.to_string(index=False))

print("\nMissing Records:", len(missing_records))
print(missing_records.to_string(index=False))

print("\nModified Records:", len(modified_records))
print(modified_records.to_string(index=False))

print("\nModified Amount Difference:",
      round(modified_records["difference"].sum(), 2))
