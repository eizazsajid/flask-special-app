"""Create the users database for the Special App.

Creates users.db with id, username, email and password (hashed).
Creates NO test account — accounts are made only through the signup page.
If an older users.db exists without an email column, the column is added.
"""
import sqlite3
import os

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "users.db")


def init_db():
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    ''')
    # Migrate an older database that has no email column yet.
    cols = [row[1] for row in c.execute("PRAGMA table_info(users)")]
    if "email" not in cols:
        c.execute("ALTER TABLE users ADD COLUMN email TEXT UNIQUE")
    conn.commit()
    conn.close()
    print("Database initialized.")


if __name__ == "__main__":
    init_db()
