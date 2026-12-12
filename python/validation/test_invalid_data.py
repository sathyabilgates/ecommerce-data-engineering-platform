import pandas as pd
import os

BASE_DIR = "../output"

# Read original customers data
df = pd.read_csv(f"{BASE_DIR}/customers.csv")

# Create one intentionally invalid record
bad_row = df.iloc[[0]].copy()

bad_row["customer_id"] = 999999
bad_row["email"] = "invalid_email"

# Add invalid record to test dataset
test_df = pd.concat([df, bad_row], ignore_index=True)

# Validate customer records
valid_mask = (
    test_df["customer_id"].notna()
    & test_df["email"].notna()
    & test_df["email"].str.match(
        r"^[\w\.-]+@[\w\.-]+\.\w+$",
        na=False
    )
    & ~test_df["customer_id"].duplicated(keep=False)
)

valid = test_df[valid_mask]
rejected = test_df[~valid_mask]

# Save test results separately
valid.to_csv(
    f"{BASE_DIR}/test/customers_test_valid.csv",
    index=False
)

rejected.to_csv(
    f"{BASE_DIR}/test/customers_test_rejected.csv",
    index=False
)

print("Total test records:", len(test_df))
print("Valid test records:", len(valid))
print("Rejected test records:", len(rejected))
