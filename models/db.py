import MySQLdb
import os

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_NAME = os.getenv("DB_NAME", "child_monitoring_db")


def get_db_connection():
    try:
        connection = MySQLdb.connect(
            host=DB_HOST,
            user=DB_USER,
            passwd=DB_PASSWORD,
            db=DB_NAME,
            charset="utf8mb4"
        )
        return connection

    except MySQLdb.Error as error:
        print("Database connection error:", error)
        return None