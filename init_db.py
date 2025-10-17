#!/usr/bin/env python3
"""
Database initialization script for BlogNest
This script will create all necessary tables and fix any schema issues.
"""

import sqlite3
import os
from datetime import datetime

def init_database():
    """Initialize the database with all required tables"""
    
    # Ensure instance directory exists
    os.makedirs('instance', exist_ok=True)
    
    db_path = 'instance/blognest.db'
    
    # Remove old database if it exists
    if os.path.exists(db_path):
        os.remove(db_path)
        print("✅ Removed old database")
    
    # Create new database connection
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    print("🔧 Creating database tables...")
    
    # Create users table
    cursor.execute('''
    CREATE TABLE users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username VARCHAR(80) UNIQUE NOT NULL,
        email VARCHAR(120) UNIQUE NOT NULL,
        password_hash VARCHAR(255) NOT NULL,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    ''')
    print("✅ Created users table")
    
    # Create posts table
    cursor.execute('''
    CREATE TABLE posts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title VARCHAR(200) NOT NULL,
        content TEXT NOT NULL,
        author VARCHAR(100) NOT NULL DEFAULT 'Anonymous',
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        user_id INTEGER,
        slug VARCHAR(200),
        published BOOLEAN DEFAULT 1,
        tags VARCHAR(500),
        image_filename VARCHAR(255),
        image_path VARCHAR(500),
        FOREIGN KEY (user_id) REFERENCES users (id)
    )
    ''')
    print("✅ Created posts table")
    
    # Create comments table
    cursor.execute('''
    CREATE TABLE comments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        content TEXT NOT NULL,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        post_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        FOREIGN KEY (post_id) REFERENCES posts (id),
        FOREIGN KEY (user_id) REFERENCES users (id)
    )
    ''')
    print("✅ Created comments table")
    
    # Create post_likes table
    cursor.execute('''
    CREATE TABLE post_likes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        post_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (post_id) REFERENCES posts (id),
        FOREIGN KEY (user_id) REFERENCES users (id),
        UNIQUE(post_id, user_id)
    )
    ''')
    print("✅ Created post_likes table")
    
    # Create a sample user for testing
    cursor.execute('''
    INSERT INTO users (username, email, password_hash, created_at)
    VALUES (?, ?, ?, ?)
    ''', ('Adil Shaikh', 'adil@test.com', 'pbkdf2:sha256:600000$dummy$hash', datetime.now()))
    
    user_id = cursor.lastrowid
    print(f"✅ Created sample user (ID: {user_id})")
    
    # Create some sample posts
    sample_posts = [
        ("Welcome to BlogNest", "This is your first blog post! Welcome to BlogNest, where you can share your thoughts and stories with the world.", "tech,blogging"),
        ("Getting Started with Blogging", "Here are some tips to get you started with your blogging journey. Remember to write about what you're passionate about!", "blogging,tips"),
    ]
    
    for title, content, tags in sample_posts:
        cursor.execute('''
        INSERT INTO posts (title, content, author, user_id, tags, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ''', (title, content, 'Adil Shaikh', user_id, tags, datetime.now()))
        print(f"✅ Created sample post: {title}")
    
    conn.commit()
    
    # Verify everything was created correctly
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = cursor.fetchall()
    print(f"\n📊 Tables created: {[table[0] for table in tables]}")
    
    cursor.execute("SELECT COUNT(*) FROM posts")
    post_count = cursor.fetchone()[0]
    print(f"📝 Sample posts created: {post_count}")
    
    cursor.execute("SELECT COUNT(*) FROM users")
    user_count = cursor.fetchone()[0]
    print(f"👤 Sample users created: {user_count}")
    
    conn.close()
    print("\n🎉 Database initialization complete!")
    print("✅ You can now run the Flask application")

if __name__ == '__main__':
    init_database()
