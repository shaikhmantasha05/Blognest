from app import db, User
import sqlite3
from flask import Flask

def update_database():
    """Add is_admin column to users table if it doesn't exist"""
    try:
        # Connect to the database
        conn = sqlite3.connect('instance/blognest.db')
        cursor = conn.cursor()
        
        # Check if is_admin column exists
        cursor.execute("PRAGMA table_info(users)")
        columns = [column[1] for column in cursor.fetchall()]
        
        if 'is_admin' not in columns:
            print("Adding is_admin column to users table...")
            cursor.execute("ALTER TABLE users ADD COLUMN is_admin BOOLEAN DEFAULT 0")
            conn.commit()
            print("Column added successfully!")
        else:
            print("is_admin column already exists.")
        
        # Create admin user if it doesn't exist
        cursor.execute("SELECT * FROM users WHERE email = 'admin@blognest.com'")
        admin = cursor.fetchone()
        
        if not admin:
            from werkzeug.security import generate_password_hash
            print("Creating admin user...")
            
            # Get the next available ID
            cursor.execute("SELECT MAX(id) FROM users")
            max_id = cursor.fetchone()[0]
            next_id = 1 if max_id is None else max_id + 1
            
            # Insert admin user
            admin_password_hash = generate_password_hash("admin123")
            cursor.execute(
                "INSERT INTO users (id, username, email, password_hash, is_admin, created_at, updated_at) VALUES (?, ?, ?, ?, ?, datetime('now'), datetime('now'))",
                (next_id, "Admin", "admin@blognest.com", admin_password_hash, 1)
            )
            conn.commit()
            print("Admin user created successfully!")
        else:
            print("Admin user already exists.")
            # Make sure the existing admin user has admin privileges
            cursor.execute("UPDATE users SET is_admin = 1 WHERE email = 'admin@blognest.com'")
            conn.commit()
            print("Admin privileges granted to admin user.")
        
        conn.close()
        print("Database update completed successfully!")
        
    except Exception as e:
        print(f"Error updating database: {e}")

if __name__ == "__main__":
    update_database()