"""SQLite connection and schema helpers for the library application."""

import os
import sqlite3
from contextlib import contextmanager
from typing import Iterator


DATABASE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "library.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS books (
    book_id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    author TEXT NOT NULL,
    isbn TEXT UNIQUE NOT NULL,
    total_copies INTEGER NOT NULL CHECK (total_copies >= 1),
    available_copies INTEGER NOT NULL
        CHECK (available_copies >= 0 AND available_copies <= total_copies)
);

CREATE TABLE IF NOT EXISTS members (
    member_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    joined_date TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS issued_books (
    issue_id INTEGER PRIMARY KEY AUTOINCREMENT,
    book_id INTEGER NOT NULL REFERENCES books (book_id) ON DELETE CASCADE,
    member_id INTEGER NOT NULL REFERENCES members (member_id),
    issue_date TEXT NOT NULL,
    due_date TEXT NOT NULL,
    return_date TEXT,
    fine_amount REAL NOT NULL DEFAULT 0.0
);
"""


@contextmanager
def get_connection(db_path: str = DATABASE_PATH) -> Iterator[sqlite3.Connection]:
    """Yield a configured SQLite connection and close it after the transaction."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def initialize_database(db_path: str = DATABASE_PATH) -> None:
    """Create the library tables if they do not already exist."""
    with get_connection(db_path) as conn:
        conn.executescript(SCHEMA)
