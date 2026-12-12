import os as portfolio_os

import mysql.connector
import pandas as pd
from faker import Faker
import random
from datetime import datetime, timedelta
import os

# --------------------------------
# 1. CONFIGURATION
# --------------------------------

fake = Faker("en_IN")
Faker.seed(42)
random.seed(42)

CUSTOMER_COUNT = 2000
PRODUCT_COUNT = 500
ORDER_COUNT = 10000

DB_CONFIG = {
    "host": "localhost",
    "user": "ecommerce_user",
    "password": portfolio_os.environ["MYSQL_PASSWORD"],
    "database": "ecommerce_db"
}

os.makedirs("../output", exist_ok=True)

# --------------------------------
# 2. CONNECT TO MYSQL
# --------------------------------

conn = mysql.connector.connect(**DB_CONFIG)
cursor = conn.cursor()

print("Connected to MySQL successfully!")

# Find existing maximum IDs so sample records are preserved
def get_max_id(table, column):
    cursor.execute(
        f"SELECT COALESCE(MAX({column}), 0) FROM {table}"
    )
    return cursor.fetchone()[0]

customer_start = get_max_id("customers", "customer_id") + 1
product_start = get_max_id("products", "product_id") + 1
order_start = get_max_id("orders", "order_id") + 1

# --------------------------------
# 3. GENERATE CUSTOMERS
# --------------------------------

print("Generating customers...")

cities = [
    ("Coimbatore", "Tamil Nadu"),
    ("Chennai", "Tamil Nadu"),
    ("Madurai", "Tamil Nadu"),
    ("Bangalore", "Karnataka"),
    ("Hyderabad", "Telangana"),
    ("Mumbai", "Maharashtra"),
    ("Pune", "Maharashtra"),
    ("Delhi", "Delhi"),
    ("Kochi", "Kerala"),
    ("Kolkata", "West Bengal")
]

customers = []

for i in range(CUSTOMER_COUNT):
    city, state = random.choice(cities)

    customers.append({
        "customer_id": customer_start + i,
        "first_name": fake.first_name(),
        "last_name": fake.last_name(),
        "email": fake.unique.email(),
        "phone": fake.numerify("##########"),
        "city": city,
        "state": state,
        "registration_date": fake.date_between(
            start_date="-2y",
            end_date="today"
        )
    })

customer_df = pd.DataFrame(customers)

# --------------------------------
# 4. GENERATE PRODUCTS
# --------------------------------

print("Generating products...")

categories = [
    "Electronics",
    "Fashion",
    "Home Appliances",
    "Accessories",
    "Books",
    "Sports"
]

products = []

for i in range(PRODUCT_COUNT):
    products.append({
        "product_id": product_start + i,
        "product_name": fake.word().title()
                + " " + random.choice(
                    ["Pro", "Plus", "Premium", "Classic"]
                ) + " " + str(i + 1),
        "category": random.choice(categories),
        "price": round(random.uniform(100, 75000), 2),
        "stock_quantity": random.randint(10, 500)
    })

product_df = pd.DataFrame(products)

# --------------------------------
# 5. GENERATE ORDERS AND ITEMS
# --------------------------------

print("Generating orders and order items...")

order_statuses = [
    "Delivered",
    "Shipped",
    "Processing",
    "Cancelled"
]

payment_methods = [
    "UPI",
    "Credit Card",
    "Debit Card",
    "Net Banking",
    "COD"
]

orders = []
order_items = []
payments = []
deliveries = []

customer_ids = customer_df["customer_id"].tolist()
product_records = product_df.to_dict("records")

start_date = datetime.now() - timedelta(days=90)

for i in range(ORDER_COUNT):

    order_id = order_start + i
    customer_id = random.choice(customer_ids)

    order_date = start_date + timedelta(
        seconds=random.randint(
            0, int((datetime.now() - start_date).total_seconds())
        )
    )

    status = random.choice(order_statuses)

    item_count = random.randint(1, 3)
    selected_products = random.sample(
        product_records, item_count
    )

    total_amount = 0

    for product in selected_products:

        quantity = random.randint(1, 3)
        unit_price = float(product["price"])
        subtotal = round(quantity * unit_price, 2)

        total_amount += subtotal

        order_items.append({
            "order_id": order_id,
            "product_id": product["product_id"],
            "quantity": quantity,
            "unit_price": unit_price,
            "subtotal": subtotal
        })

    total_amount = round(total_amount, 2)

    orders.append({
        "order_id": order_id,
        "customer_id": customer_id,
        "order_date": order_date,
        "order_status": status,
        "total_amount": total_amount
    })

    payment_status = (
        "Pending" if status == "Processing"
        else "Failed" if status == "Cancelled"
        else "Success"
    )

    payments.append({
        "order_id": order_id,
        "payment_date": order_date + timedelta(minutes=5),
        "payment_method": random.choice(payment_methods),
        "payment_status": payment_status,
        "amount": total_amount
    })

    delivery_status = {
        "Delivered": "Delivered",
        "Shipped": "In Transit",
        "Processing": "Pending",
        "Cancelled": "Cancelled"
    }[status]

    deliveries.append({
        "order_id": order_id,
        "delivery_date": (
            order_date.date() + timedelta(days=random.randint(2, 7))
        ),
        "delivery_status": delivery_status,
        "courier_name": random.choice(
            ["BlueDart", "Delhivery", "DTDC", "Ecom Express"]
        ),
        "tracking_number": f"ECOM{order_id}"
    })

order_df = pd.DataFrame(orders)
order_item_df = pd.DataFrame(order_items)
payment_df = pd.DataFrame(payments)
delivery_df = pd.DataFrame(deliveries)

# --------------------------------
# 6. INSERT INTO MYSQL
# --------------------------------

print("Inserting records into MySQL...")

try:
    cursor.executemany("""
        INSERT INTO customers
        (customer_id, first_name, last_name, email,
         phone, city, state, registration_date)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
    """, customer_df.values.tolist())

    cursor.executemany("""
        INSERT INTO products
        (product_id, product_name, category, price, stock_quantity)
        VALUES (%s,%s,%s,%s,%s)
    """, product_df.values.tolist())

    cursor.executemany("""
        INSERT INTO orders
        (order_id, customer_id, order_date, order_status, total_amount)
        VALUES (%s,%s,%s,%s,%s)
    """, order_df.values.tolist())

    cursor.executemany("""
        INSERT INTO order_items
        (order_id, product_id, quantity, unit_price, subtotal)
        VALUES (%s,%s,%s,%s,%s)
    """, order_item_df.values.tolist())

    cursor.executemany("""
        INSERT INTO payments
        (order_id, payment_date, payment_method, payment_status, amount)
        VALUES (%s,%s,%s,%s,%s)
    """, payment_df.values.tolist())

    cursor.executemany("""
        INSERT INTO delivery
        (order_id, delivery_date, delivery_status,
         courier_name, tracking_number)
        VALUES (%s,%s,%s,%s,%s)
    """, delivery_df.values.tolist())

    conn.commit()

    print("MySQL insertion completed successfully!")

except Exception as error:
    conn.rollback()
    print("Error occurred:", error)
    raise

# --------------------------------
# 7. EXPORT CSV FILES
# --------------------------------

print("Exporting CSV files...")

datasets = {
    "customers": customer_df,
    "products": product_df,
    "orders": order_df,
    "order_items": order_item_df,
    "payments": payment_df,
    "delivery": delivery_df
}

for name, df in datasets.items():
    df.to_csv(
        f"../output/{name}.csv",
        index=False
    )
    print(f"{name}.csv exported: {len(df)} records")

# --------------------------------
# 8. FINAL SUMMARY
# --------------------------------

print("\n========== PROJECT SUMMARY ==========")

for name, df in datasets.items():
    print(f"{name}: {len(df)} records")

print("Total records:", sum(len(df) for df in datasets.values()))

cursor.close()
conn.close()

print("\nE-Commerce data generation completed!")
