import os
import sqlite3
import sys
from contextlib import closing

if getattr(sys, "frozen", False):  # running as a packaged app
    DATABASE = os.path.join(os.path.expanduser("~"), "tasks.db")
else:
    DATABASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tasks.db")


def connect():
    return closing(sqlite3.connect(DATABASE))


def init_db():
    with connect() as db, db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                text TEXT NOT NULL,
                done INTEGER NOT NULL DEFAULT 0,
                assignee TEXT NOT NULL DEFAULT '',
                due TEXT NOT NULL DEFAULT ''
            )
        """)
        db.execute("""CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY, username TEXT UNIQUE COLLATE NOCASE NOT NULL,
            password TEXT NOT NULL, team INTEGER NOT NULL)""")
        columns = [c[1] for c in db.execute("PRAGMA table_info(tasks)")]
        if "owner" not in columns:  # existing tasks go to the team list
            db.execute("ALTER TABLE tasks ADD owner INTEGER NOT NULL DEFAULT 0")
            db.execute("ALTER TABLE tasks ADD shared INTEGER NOT NULL DEFAULT 1")


def query(sql, args=()):
    with connect() as db, db:
        db.row_factory = sqlite3.Row
        cursor = db.execute(sql, args)
        return [dict(r) for r in cursor.fetchall()], cursor.lastrowid