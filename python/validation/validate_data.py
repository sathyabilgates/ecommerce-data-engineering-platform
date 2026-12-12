import pandas as pd
import os

BASE_DIR = "../output"

os.makedirs("../output/valid", exist_ok=True)
os.makedirs("../output/rejected", exist_ok=True)

print("Starting Data Validation...")

# Read customers CSV
df = pd.read_csv(f"{BASE_DIR}/customers.csv")

print("Total customer records:", len(df))

# Validation rules
valid_mask = (
    df["customer_id"].notna()
    & df["email"].notna()
    & df["email"].str.match(
        r"^[\w\.-]+@[\w\.-]+\.\w+$",
        na=False
    )
    & ~df["customer_id"].duplicated(keep=False)
)

# Separate valid and rejected records
valid_records = df[valid_mask]
rejected_records = df[~valid_mask]

# Save CSV files
valid_records.to_csv(
    f"{BASE_DIR}/valid/customers_valid.csv",
    index=False
)

rejected_records.to_csv(
    f"{BASE_DIR}/rejected/customers_rejected.csv",
    index=False
)

print("Valid customers:", len(valid_records))
print("Rejected customers:", len(rejected_records))

print("Customer validation completed!")
# --------------------------------
# PRODUCTS DATA VALIDATION
# --------------------------------

print("\nStarting Products Validation...")

# Read products CSV
products_df = pd.read_csv(f"{BASE_DIR}/products.csv")

print("Total products:", len(products_df))

# Validation rules
products_valid_mask = (
    products_df["product_id"].notna()
    & products_df["product_name"].notna()
    & products_df["product_name"].str.strip().ne("")
    & products_df["price"].notna()
    & (products_df["price"] > 0)
    & products_df["stock_quantity"].notna()
    & (products_df["stock_quantity"] >= 0)
    & ~products_df["product_id"].duplicated(keep=False)
)

# Separate valid and rejected records
products_valid = products_df[products_valid_mask]
products_rejected = products_df[~products_valid_mask]

# Save valid records
products_valid.to_csv(
    f"{BASE_DIR}/valid/products_valid.csv",
    index=False
)

# Save rejected records
products_rejected.to_csv(
    f"{BASE_DIR}/rejected/products_rejected.csv",
    index=False
)

print("Valid products:", len(products_valid))
print("Rejected products:", len(products_rejected))

print("Products validation completed!")
# --------------------------------
# ORDERS DATA VALIDATION
# --------------------------------

print("\nStarting Orders Validation...")

orders_df = pd.read_csv(f"{BASE_DIR}/orders.csv")

print("Total orders:", len(orders_df))

# Get valid customer IDs
valid_customer_ids = set(
    pd.read_csv(f"{BASE_DIR}/valid/customers_valid.csv")["customer_id"]
)

allowed_status = [
    "Pending",
    "Processing",
    "Shipped",
    "Delivered",
    "Cancelled"
]

# Convert date column
orders_df["order_date"] = pd.to_datetime(
    orders_df["order_date"],
    errors="coerce"
)

# Validation rules
orders_valid_mask = (
    orders_df["order_id"].notna()
    & orders_df["customer_id"].notna()
    & orders_df["customer_id"].isin(valid_customer_ids)
    & orders_df["order_date"].notna()
    & orders_df["order_status"].isin(allowed_status)
    & orders_df["total_amount"].notna()
    & (orders_df["total_amount"] > 0)
    & ~orders_df["order_id"].duplicated(keep=False)
)

orders_valid = orders_df[orders_valid_mask]
orders_rejected = orders_df[~orders_valid_mask]

# Save valid records
orders_valid.to_csv(
    f"{BASE_DIR}/valid/orders_valid.csv",
    index=False
)

# Save rejected records
orders_rejected.to_csv(
    f"{BASE_DIR}/rejected/orders_rejected.csv",
    index=False
)

print("Valid orders:", len(orders_valid))
print("Rejected orders:", len(orders_rejected))

print("Orders validation completed!")
# --------------------------------
# ORDER ITEMS DATA VALIDATION
# --------------------------------

print("\nStarting Order Items Validation...")

items_df = pd.read_csv(f"{BASE_DIR}/order_items.csv")

print("Total order items:", len(items_df))

# Get valid order IDs and product IDs
valid_order_ids = set(
    pd.read_csv(f"{BASE_DIR}/valid/orders_valid.csv")["order_id"]
)

valid_product_ids = set(
    pd.read_csv(f"{BASE_DIR}/valid/products_valid.csv")["product_id"]
)

# Calculate expected subtotal
expected_subtotal = (
    items_df["quantity"] * items_df["unit_price"]
)

# Validation rules
items_valid_mask = (
    items_df["order_id"].notna()
    & items_df["order_id"].isin(valid_order_ids)
    & items_df["product_id"].isin(valid_product_ids)
    & items_df["quantity"].notna()
    & (items_df["quantity"] > 0)
    & items_df["unit_price"].notna()
    & (items_df["unit_price"] > 0)
    & items_df["subtotal"].notna()
    & ((items_df["subtotal"] - expected_subtotal).abs() < 0.01)
)

items_valid = items_df[items_valid_mask]
items_rejected = items_df[~items_valid_mask]

# Save valid records
items_valid.to_csv(
    f"{BASE_DIR}/valid/order_items_valid.csv",
    index=False
)

# Save rejected records
items_rejected.to_csv(
    f"{BASE_DIR}/rejected/order_items_rejected.csv",
    index=False
)

print("Valid order items:", len(items_valid))
print("Rejected order items:", len(items_rejected))

print("Order Items validation completed!")
# --------------------------------
# PAYMENTS DATA VALIDATION
# --------------------------------

print("\nStarting Payments Validation...")

payments_df = pd.read_csv(f"{BASE_DIR}/payments.csv")

print("Total payments:", len(payments_df))

# Get valid order IDs
valid_order_ids = set(
    pd.read_csv(f"{BASE_DIR}/valid/orders_valid.csv")["order_id"]
)

# Allowed payment methods and statuses
allowed_methods = [
    "UPI",
    "Credit Card",
    "Debit Card",
    "Net Banking",
    "COD"
]

allowed_payment_status = [
    "Success",
    "Pending",
    "Failed"
]

# Convert payment date
payments_df["payment_date"] = pd.to_datetime(
    payments_df["payment_date"],
    errors="coerce"
)

# Validation rules
payments_valid_mask = (
    payments_df["order_id"].notna()
    & payments_df["order_id"].isin(valid_order_ids)
    & payments_df["payment_date"].notna()
    & payments_df["payment_method"].isin(allowed_methods)
    & payments_df["payment_status"].isin(allowed_payment_status)
    & payments_df["amount"].notna()
    & (payments_df["amount"] > 0)
)

# Separate records
payments_valid = payments_df[payments_valid_mask]
payments_rejected = payments_df[~payments_valid_mask]

# Save valid records
payments_valid.to_csv(
    f"{BASE_DIR}/valid/payments_valid.csv",
    index=False
)

# Save rejected records
payments_rejected.to_csv(
    f"{BASE_DIR}/rejected/payments_rejected.csv",
    index=False
)

print("Valid payments:", len(payments_valid))
print("Rejected payments:", len(payments_rejected))

print("Payments validation completed!")
# --------------------------------
# DELIVERY DATA VALIDATION
# --------------------------------

print("\nStarting Delivery Validation...")

delivery_df = pd.read_csv(f"{BASE_DIR}/delivery.csv")

print("Total delivery records:", len(delivery_df))

# Get valid order IDs
valid_order_ids = set(
    pd.read_csv(f"{BASE_DIR}/valid/orders_valid.csv")["order_id"]
)

# Allowed delivery statuses
allowed_delivery_status = [
    "Pending",
    "Shipped",
    "In Transit",
    "Delivered",
    "Cancelled"
]

# Convert delivery date
delivery_df["delivery_date"] = pd.to_datetime(
    delivery_df["delivery_date"],
    errors="coerce"
)

# Validation rules
delivery_valid_mask = (
    delivery_df["order_id"].notna()
    & delivery_df["order_id"].isin(valid_order_ids)
    & delivery_df["delivery_date"].notna()
    & delivery_df["delivery_status"].isin(allowed_delivery_status)
    & delivery_df["courier_name"].notna()
    & delivery_df["courier_name"].str.strip().ne("")
    & delivery_df["tracking_number"].notna()
    & delivery_df["tracking_number"].str.strip().ne("")
)

# Separate valid and rejected records
delivery_valid = delivery_df[delivery_valid_mask]
delivery_rejected = delivery_df[~delivery_valid_mask]

# Save valid records
delivery_valid.to_csv(
    f"{BASE_DIR}/valid/delivery_valid.csv",
    index=False
)

# Save rejected records
delivery_rejected.to_csv(
    f"{BASE_DIR}/rejected/delivery_rejected.csv",
    index=False
)

print("Valid delivery records:", len(delivery_valid))
print("Rejected delivery records:", len(delivery_rejected))

print("Delivery validation completed!")
# --------------------------------
# DATA QUALITY SUMMARY REPORT
# --------------------------------

summary = pd.DataFrame([
    ["Customers", len(df), len(valid_records), len(rejected_records)],
    ["Products", len(products_df), len(products_valid), len(products_rejected)],
    ["Orders", len(orders_df), len(orders_valid), len(orders_rejected)],
    ["Order Items", len(items_df), len(items_valid), len(items_rejected)],
    ["Payments", len(payments_df), len(payments_valid), len(payments_rejected)],
    ["Delivery", len(delivery_df), len(delivery_valid), len(delivery_rejected)]
], columns=["Table_Name", "Total_Records", "Valid_Records", "Rejected_Records"])

summary.to_csv(
    f"{BASE_DIR}/validation_summary.csv",
    index=False
)

print("\nData Quality Summary Report Generated!")
print(summary)
