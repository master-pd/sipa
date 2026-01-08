"""
===========================================================
db.py
-----------------------------------------------------------
Production-grade SQLite database layer
Python 3.12+ compatible
Telegram Bot Backend Core

Author: (Your Bot System)
===========================================================

DESIGN GOALS
------------
✔ No hardcoded config
✔ Thread-safe SQLite usage
✔ Clean separation of concerns
✔ Expandable without breaking
✔ Termux & PC friendly
✔ Production logging ready
✔ Admin controlled logic only

TABLES
------
1. config      -> runtime configuration
2. users       -> all users
3. premium     -> premium history
4. media       -> uploaded media registry
5. logs        -> internal bot logs
"""

import sqlite3
import threading
import time
import os
from typing import Optional, Any, Dict, List

# =========================================================
# DATABASE PATH & LOCK
# =========================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "bot.db")

_db_lock = threading.Lock()

# Ensure data directory exists
os.makedirs(DATA_DIR, exist_ok=True)

# =========================================================
# DATABASE CONNECTION HANDLER
# =========================================================

class Database:
    """
    Central database handler.
    Uses a single connection with thread lock.
    """

    def __init__(self):
        self.conn = sqlite3.connect(
            DB_PATH,
            check_same_thread=False,
            isolation_level=None  # autocommit
        )
        self.conn.row_factory = sqlite3.Row
        self.cursor = self.conn.cursor()

    def execute(self, query: str, params: tuple = ()) -> sqlite3.Cursor:
        with _db_lock:
            cur = self.cursor.execute(query, params)
            return cur

    def fetchone(self, query: str, params: tuple = ()) -> Optional[sqlite3.Row]:
        with _db_lock:
            cur = self.cursor.execute(query, params)
            return cur.fetchone()

    def fetchall(self, query: str, params: tuple = ()) -> List[sqlite3.Row]:
        with _db_lock:
            cur = self.cursor.execute(query, params)
            return cur.fetchall()

    def close(self):
        with _db_lock:
            self.conn.close()

db = Database()

# =========================================================
# DATABASE INITIALIZATION
# =========================================================

def init_db() -> None:
    """
    Initialize all required tables.
    Safe to call multiple times.
    """

    # ---------------- CONFIG TABLE ----------------
    db.execute("""
    CREATE TABLE IF NOT EXISTS config (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL,
        updated_at INTEGER
    )
    """)

    # ---------------- USERS TABLE -----------------
    db.execute("""
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        first_name TEXT,
        joined_at INTEGER,
        last_active INTEGER,
        is_banned INTEGER DEFAULT 0
    )
    """)

    # ---------------- PREMIUM TABLE ----------------
    db.execute("""
    CREATE TABLE IF NOT EXISTS premium (
        user_id INTEGER,
        start_at INTEGER,
        expire_at INTEGER,
        approved_by INTEGER,
        PRIMARY KEY (user_id, start_at)
    )
    """)

    # ---------------- MEDIA TABLE ------------------
    db.execute("""
    CREATE TABLE IF NOT EXISTS media (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        type TEXT,
        url TEXT,
        uploaded_by INTEGER,
        uploaded_at INTEGER
    )
    """)

    # ---------------- LOGS TABLE -------------------
    db.execute("""
    CREATE TABLE IF NOT EXISTS logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        level TEXT,
        message TEXT,
        created_at INTEGER
    )
    """)

# =========================================================
# CONFIG MANAGEMENT
# =========================================================

def set_config(key: str, value: str) -> None:
    db.execute(
        "REPLACE INTO config (key, value, updated_at) VALUES (?, ?, ?)",
        (key, value, int(time.time()))
    )

def get_config(key: str) -> Optional[str]:
    row = db.fetchone(
        "SELECT value FROM config WHERE key=?",
        (key,)
    )
    return row["value"] if row else None

def get_all_config() -> Dict[str, str]:
    rows = db.fetchall("SELECT key, value FROM config")
    return {row["key"]: row["value"] for row in rows}

# =========================================================
# USER MANAGEMENT
# =========================================================

def add_user(user_id: int, username: str = "", first_name: str = "") -> None:
    now = int(time.time())
    db.execute("""
    INSERT OR IGNORE INTO users 
    (user_id, username, first_name, joined_at, last_active)
    VALUES (?, ?, ?, ?, ?)
    """, (user_id, username, first_name, now, now))

def update_last_active(user_id: int) -> None:
    db.execute(
        "UPDATE users SET last_active=? WHERE user_id=?",
        (int(time.time()), user_id)
    )

def ban_user(user_id: int) -> None:
    db.execute(
        "UPDATE users SET is_banned=1 WHERE user_id=?",
        (user_id,)
    )

def unban_user(user_id: int) -> None:
    db.execute(
        "UPDATE users SET is_banned=0 WHERE user_id=?",
        (user_id,)
    )

def is_banned(user_id: int) -> bool:
    row = db.fetchone(
        "SELECT is_banned FROM users WHERE user_id=?",
        (user_id,)
    )
    return bool(row["is_banned"]) if row else False

# =========================================================
# PREMIUM SYSTEM
# =========================================================

def grant_premium(user_id: int, days: int, approved_by: int) -> None:
    start = int(time.time())
    expire = start + (days * 86400)

    db.execute("""
    INSERT INTO premium (user_id, start_at, expire_at, approved_by)
    VALUES (?, ?, ?, ?)
    """, (user_id, start, expire, approved_by))

def has_active_premium(user_id: int) -> bool:
    now = int(time.time())
    row = db.fetchone("""
    SELECT 1 FROM premium
    WHERE user_id=? AND expire_at>?
    ORDER BY expire_at DESC
    LIMIT 1
    """, (user_id, now))
    return row is not None

def premium_expire_time(user_id: int) -> Optional[int]:
    row = db.fetchone("""
    SELECT expire_at FROM premium
    WHERE user_id=?
    ORDER BY expire_at DESC
    LIMIT 1
    """, (user_id,))
    return row["expire_at"] if row else None

# =========================================================
# MEDIA REGISTRY
# =========================================================

def save_media(media_type: str, url: str, uploader: int) -> None:
    db.execute("""
    INSERT INTO media (type, url, uploaded_by, uploaded_at)
    VALUES (?, ?, ?, ?)
    """, (media_type, url, uploader, int(time.time())))

def get_all_media() -> List[Dict[str, Any]]:
    rows = db.fetchall("SELECT * FROM media ORDER BY uploaded_at DESC")
    return [dict(row) for row in rows]

# =========================================================
# LOGGING SYSTEM
# =========================================================

def log(level: str, message: str) -> None:
    db.execute("""
    INSERT INTO logs (level, message, created_at)
    VALUES (?, ?, ?)
    """, (level.upper(), message, int(time.time())))

def get_logs(limit: int = 100) -> List[Dict[str, Any]]:
    rows = db.fetchall("""
    SELECT * FROM logs
    ORDER BY created_at DESC
    LIMIT ?
    """, (limit,))
    return [dict(row) for row in rows]

# =========================================================
# INIT ON IMPORT
# =========================================================

init_db()
log("INFO", "Database initialized successfully")
