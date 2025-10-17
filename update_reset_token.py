import sqlite3
import os

# Path to the database file
db_path = os.path.join('instance', 'blognest.db')

# Connect to the database
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# Check if the columns already exist
cursor.execute("PRAGMA table_info(users)")
columns = [column[1] for column in cursor.fetchall()]

# Add reset_token column if it doesn't exist
if 'reset_token' not in columns:
    cursor.execute("ALTER TABLE users ADD COLUMN reset_token TEXT")
    print("Added reset_token column to users table")

# Add reset_token_expiry column if it doesn't exist
if 'reset_token_expiry' not in columns:
    cursor.execute("ALTER TABLE users ADD COLUMN reset_token_expiry TIMESTAMP")
    print("Added reset_token_expiry column to users table")

# Commit the changes and close the connection
conn.commit()
conn.close()

print("Database update completed successfully!")