import os as portfolio_os

import mysql.connector

try:
    connection = mysql.connector.connect(
        host="localhost",
        user="ecommerce_user",
        password=portfolio_os.environ["MYSQL_PASSWORD"],
        database="ecommerce_db"
    )

    if connection.is_connected():
        print("MySQL connection successful!")

        cursor = connection.cursor()
        cursor.execute("SHOW TABLES")

        print("\nAvailable tables:")

        for table in cursor.fetchall():
            print(table[0])

        cursor.close()
        connection.close()

except mysql.connector.Error as error:
    print("Database connection failed:", error)
