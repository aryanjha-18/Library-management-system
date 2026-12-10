"""Library data access and business rules."""

import re
import sqlite3
from datetime import date, timedelta
from typing import Any

from database import DATABASE_PATH, get_connection, initialize_database


class LibraryError(Exception):
    """Base exception for expected library-operation errors."""


class NotFoundError(LibraryError):
    """Raised when a requested library record does not exist."""


class ConflictError(LibraryError):
    """Raised when a requested operation conflicts with library state."""


class LibraryManager:
    """Manage books, members, and borrowing records in SQLite."""

    def __init__(self, db_path: str = DATABASE_PATH) -> None:
        """Initialize the database and retain its path for future operations."""
        self.db_path = db_path
        initialize_database(self.db_path)

    @staticmethod
    def _validate_text(value: str, field_name: str) -> str:
        """Return trimmed text or reject an empty/non-text value."""
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field_name} cannot be empty.")
        return value.strip()

    @staticmethod
    def _validate_id(value: int, field_name: str) -> int:
        """Ensure an identifier is a positive integer (not a boolean)."""
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"{field_name} must be a positive whole number.")
        return value

    @staticmethod
    def _validate_date(value: date | None, field_name: str) -> date:
        """Validate an optional date argument, defaulting to today's date."""
        if value is None:
            return date.today()
        if not isinstance(value, date):
            raise ValueError(f"{field_name} must be a date.")
        return value

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        """Convert one SQLite row to a regular dictionary."""
        return dict(row)

    def add_book(
        self, title: str, author: str, isbn: str, total_copies: int
    ) -> int:
        """Add a book and return its generated book ID."""
        title = self._validate_text(title, "Title")
        author = self._validate_text(author, "Author")
        isbn = self._validate_text(isbn, "ISBN")
        if (
            isinstance(total_copies, bool)
            or not isinstance(total_copies, int)
            or total_copies < 1
        ):
            raise ValueError("Total copies must be a positive whole number.")

        try:
            with get_connection(self.db_path) as conn:
                cursor = conn.execute(
                    """
                    INSERT INTO books
                        (title, author, isbn, total_copies, available_copies)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (title, author, isbn, total_copies, total_copies),
                )
                return int(cursor.lastrowid)
        except sqlite3.IntegrityError as exc:
            if "books.isbn" in str(exc):
                raise ConflictError("A book with this ISBN already exists.") from exc
            raise LibraryError(f"Could not add book: {exc}") from exc

    def search_books(self, query: str) -> list[dict[str, Any]]:
        """Find books by partial title, author, or ISBN match."""
        query = self._validate_text(query, "Search term")
        pattern = f"%{query}%"
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT book_id, title, author, isbn, total_copies, available_copies
                FROM books
                WHERE title LIKE ? OR author LIKE ? OR isbn LIKE ?
                ORDER BY title COLLATE NOCASE, book_id
                """,
                (pattern, pattern, pattern),
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def get_all_books(self) -> list[dict[str, Any]]:
        """Return all books ordered by title."""
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT book_id, title, author, isbn, total_copies, available_copies
                FROM books
                ORDER BY title COLLATE NOCASE, book_id
                """
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def delete_book(self, book_id: int) -> None:
        """Delete a book with no active issues and its associated issue history."""
        book_id = self._validate_id(book_id, "Book ID")
        with get_connection(self.db_path) as conn:
            book = conn.execute(
                "SELECT book_id FROM books WHERE book_id = ?", (book_id,)
            ).fetchone()
            if book is None:
                raise NotFoundError(f"Book ID {book_id} was not found.")
            active = conn.execute(
                """
                SELECT 1 FROM issued_books
                WHERE book_id = ? AND return_date IS NULL
                LIMIT 1
                """,
                (book_id,),
            ).fetchone()
            if active is not None:
                raise ConflictError(
                    "This book cannot be deleted while copies are issued."
                )
            conn.execute("DELETE FROM books WHERE book_id = ?", (book_id,))

    def register_member(self, name: str, email: str) -> int:
        """Register a member and return the generated member ID."""
        name = self._validate_text(name, "Name")
        email = self._validate_text(email, "Email")
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise ValueError(
                "Enter a valid email address (for example, name@example.com)."
            )
        try:
            with get_connection(self.db_path) as conn:
                cursor = conn.execute(
                    """
                    INSERT INTO members (name, email, joined_date)
                    VALUES (?, ?, ?)
                    """,
                    (name, email, date.today().isoformat()),
                )
                return int(cursor.lastrowid)
        except sqlite3.IntegrityError as exc:
            if "members.email" in str(exc):
                raise ConflictError("A member with this email already exists.") from exc
            raise LibraryError(f"Could not register member: {exc}") from exc

    def get_all_members(self) -> list[dict[str, Any]]:
        """Return all registered members ordered by name."""
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT member_id, name, email, joined_date
                FROM members
                ORDER BY name COLLATE NOCASE, member_id
                """
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def get_member_history(self, member_id: int) -> list[dict[str, Any]]:
        """Return a member's borrowing history, including returned books."""
        member_id = self._validate_id(member_id, "Member ID")
        with get_connection(self.db_path) as conn:
            member = conn.execute(
                "SELECT member_id FROM members WHERE member_id = ?", (member_id,)
            ).fetchone()
            if member is None:
                raise NotFoundError(f"Member ID {member_id} was not found.")
            rows = conn.execute(
                """
                SELECT i.issue_id, b.title AS book_title, i.issue_date, i.due_date,
                       i.return_date, i.fine_amount
                FROM issued_books AS i
                JOIN books AS b ON b.book_id = i.book_id
                WHERE i.member_id = ?
                ORDER BY i.issue_date DESC, i.issue_id DESC
                """,
                (member_id,),
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def issue_book(
        self,
        book_id: int,
        member_id: int,
        issue_date: date | None = None,
    ) -> int:
        """Issue one available copy for 14 days and return the issue ID."""
        book_id = self._validate_id(book_id, "Book ID")
        member_id = self._validate_id(member_id, "Member ID")
        issued_on = self._validate_date(issue_date, "Issue date")
        due_on = issued_on + timedelta(days=14)
        try:
            with get_connection(self.db_path) as conn:
                conn.execute("BEGIN IMMEDIATE")
                book = conn.execute(
                    "SELECT available_copies FROM books WHERE book_id = ?",
                    (book_id,),
                ).fetchone()
                if book is None:
                    raise NotFoundError(f"Book ID {book_id} was not found.")
                member = conn.execute(
                    "SELECT member_id FROM members WHERE member_id = ?",
                    (member_id,),
                ).fetchone()
                if member is None:
                    raise NotFoundError(f"Member ID {member_id} was not found.")
                if book["available_copies"] < 1:
                    raise ConflictError(
                        "No copies of this book are currently available."
                    )
                existing = conn.execute(
                    """
                    SELECT 1 FROM issued_books
                    WHERE book_id = ? AND member_id = ? AND return_date IS NULL
                    LIMIT 1
                    """,
                    (book_id, member_id),
                ).fetchone()
                if existing is not None:
                    raise ConflictError(
                        "This member already has an unreturned copy of this book."
                    )
                update = conn.execute(
                    """
                    UPDATE books SET available_copies = available_copies - 1
                    WHERE book_id = ? AND available_copies > 0
                    """,
                    (book_id,),
                )
                if update.rowcount != 1:
                    raise ConflictError(
                        "No copies of this book are currently available."
                    )
                cursor = conn.execute(
                    """
                    INSERT INTO issued_books
                        (book_id, member_id, issue_date, due_date)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        book_id,
                        member_id,
                        issued_on.isoformat(),
                        due_on.isoformat(),
                    ),
                )
                return int(cursor.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise LibraryError(f"Could not issue book: {exc}") from exc

    def return_book(
        self, issue_id: int, return_date: date | None = None
    ) -> float:
        """Return an issued book and return its late fee in rupees."""
        issue_id = self._validate_id(issue_id, "Issue ID")
        returned_on = self._validate_date(return_date, "Return date")
        with get_connection(self.db_path) as conn:
            conn.execute("BEGIN IMMEDIATE")
            issue = conn.execute(
                """
                SELECT book_id, due_date, return_date
                FROM issued_books
                WHERE issue_id = ?
                """,
                (issue_id,),
            ).fetchone()
            if issue is None:
                raise NotFoundError(f"Issue ID {issue_id} was not found.")
            if issue["return_date"] is not None:
                raise ConflictError("This book has already been returned.")
            try:
                due_on = date.fromisoformat(issue["due_date"])
            except ValueError as exc:
                raise LibraryError("The stored due date is invalid.") from exc
            overdue_days = max((returned_on - due_on).days, 0)
            fine_amount = float(overdue_days * 10)
            conn.execute(
                """
                UPDATE issued_books
                SET return_date = ?, fine_amount = ?
                WHERE issue_id = ? AND return_date IS NULL
                """,
                (returned_on.isoformat(), fine_amount, issue_id),
            )
            conn.execute(
                """
                UPDATE books
                SET available_copies = available_copies + 1
                WHERE book_id = ?
                """,
                (issue["book_id"],),
            )
        return fine_amount

    def get_active_issues(self) -> list[dict[str, Any]]:
        """Return active issues with their book and member names."""
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT i.issue_id, b.title AS book_title, m.name AS member_name,
                       i.issue_date, i.due_date
                FROM issued_books AS i
                JOIN books AS b ON b.book_id = i.book_id
                JOIN members AS m ON m.member_id = i.member_id
                WHERE i.return_date IS NULL
                ORDER BY i.due_date, i.issue_id
                """
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]
