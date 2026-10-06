import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL


load_dotenv()

DATABASE_URL = URL.create(
    drivername="mysql+pymysql",
    username=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
    host=os.getenv("DB_HOST"),
    port=int(os.getenv("DB_PORT", 3306)),
    database=os.getenv("DB_NAME"),
)

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
)


def test_connection():
    try:
        with engine.connect() as connection:

            database_name = connection.execute(
                text("SELECT DATABASE();")
            ).scalar()

            print("✅ MySQL connection successful.")
            print(f"Connected database: {database_name}")

            print("\nAvailable tables:")

            tables = connection.execute(
                text("SHOW TABLES;")
            )

            for table in tables:
                print(f"- {table[0]}")

    except Exception as error:
        print("❌ MySQL connection failed.")
        print(error)


if __name__ == "__main__":
    test_connection()