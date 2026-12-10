"""Automated tests for the library management system."""

import os
import tempfile
import unittest
from datetime import date, timedelta

from models import (
    ConflictError,
    LibraryManager,
    NotFoundError,
)


class LibraryManagerTests(unittest.TestCase):
    """Test library features using an isolated temporary database."""

    def setUp(self) -> None:
        """Create a fresh manager and database for each test."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_library.db")
        self.manager = LibraryManager(self.db_path)

    def tearDown(self) -> None:
        """Remove the temporary database after each test."""
        self.temp_dir.cleanup()

    def create_book(self, copies: int = 2) -> int:
        """Create a standard test book."""
        return self.manager.add_book(
            "The Hobbit", "J. R. R. Tolkien", "ISBN-001", copies
        )

    def create_member(self, email: str = "reader@example.com") -> int:
        """Register a standard test member."""
        return self.manager.register_member("Test Reader", email)

    def test_book_creation_search_and_listing(self) -> None:
        book_id = self.create_book()
        self.assertEqual(book_id, 1)
        books = self.manager.search_books("hob")
        self.assertEqual(books[0]["book_id"], book_id)
        self.assertEqual(len(self.manager.get_all_books()), 1)

    def test_duplicate_isbn_and_invalid_book_values(self) -> None:
        self.create_book()
        with self.assertRaises(ConflictError):
            self.manager.add_book("Another", "Author", "ISBN-001", 1)
        with self.assertRaises(ValueError):
            self.manager.add_book(" ", "Author", "ISBN-002", 1)
        with self.assertRaises(ValueError):
            self.manager.add_book("Title", "Author", "ISBN-003", 0)

    def test_member_registration_and_email_validation(self) -> None:
        member_id = self.create_member()
        self.assertEqual(self.manager.get_all_members()[0]["member_id"], member_id)
        with self.assertRaises(ConflictError):
            self.create_member()
        with self.assertRaises(ValueError):
            self.manager.register_member("Reader", "not-an-email")

    def test_issue_decreases_availability_and_sets_due_date(self) -> None:
        book_id = self.create_book()
        member_id = self.create_member()
        issued_on = date(2026, 1, 1)
        issue_id = self.manager.issue_book(book_id, member_id, issued_on)
        issue = self.manager.get_active_issues()[0]
        self.assertEqual(issue["issue_id"], issue_id)
        self.assertEqual(issue["issue_date"], issued_on.isoformat())
        self.assertEqual(
            issue["due_date"], (issued_on + timedelta(days=14)).isoformat()
        )
        self.assertEqual(self.manager.get_all_books()[0]["available_copies"], 1)

    def test_issue_prevents_unavailable_and_duplicate_active_borrowing(self) -> None:
        book_id = self.create_book(copies=1)
        member_id = self.create_member()
        self.manager.issue_book(book_id, member_id)
        with self.assertRaises(ConflictError):
            self.manager.issue_book(book_id, member_id)
        other_member_id = self.create_member("other@example.com")
        with self.assertRaises(ConflictError):
            self.manager.issue_book(book_id, other_member_id)
        self.assertEqual(self.manager.get_all_books()[0]["available_copies"], 0)

    def test_issue_reports_missing_book_or_member(self) -> None:
        with self.assertRaises(NotFoundError):
            self.manager.issue_book(1, 1)
        book_id = self.create_book()
        with self.assertRaises(NotFoundError):
            self.manager.issue_book(book_id, 1)

    def test_return_calculates_late_fee_and_updates_availability(self) -> None:
        book_id = self.create_book(copies=1)
        member_id = self.create_member()
        issued_on = date(2026, 2, 1)
        issue_id = self.manager.issue_book(book_id, member_id, issued_on)
        return_on = issued_on + timedelta(days=17)
        fine = self.manager.return_book(issue_id, return_on)
        self.assertEqual(fine, 30.0)
        self.assertEqual(self.manager.get_all_books()[0]["available_copies"], 1)
        history = self.manager.get_member_history(member_id)
        self.assertEqual(history[0]["return_date"], return_on.isoformat())
        self.assertEqual(history[0]["fine_amount"], 30.0)

    def test_on_time_return_has_no_fine_and_cannot_be_returned_twice(self) -> None:
        book_id = self.create_book(copies=1)
        member_id = self.create_member()
        issued_on = date(2026, 3, 1)
        issue_id = self.manager.issue_book(book_id, member_id, issued_on)
        self.assertEqual(
            self.manager.return_book(issue_id, issued_on + timedelta(days=14)),
            0.0,
        )
        with self.assertRaises(ConflictError):
            self.manager.return_book(issue_id)

    def test_return_missing_issue_and_invalid_identifiers(self) -> None:
        with self.assertRaises(NotFoundError):
            self.manager.return_book(999)
        with self.assertRaises(ValueError):
            self.manager.return_book(-1)

    def test_active_issue_view_and_book_deletion_rules(self) -> None:
        book_id = self.create_book(copies=1)
        member_id = self.create_member()
        issue_id = self.manager.issue_book(book_id, member_id)
        self.assertEqual(len(self.manager.get_active_issues()), 1)
        with self.assertRaises(ConflictError):
            self.manager.delete_book(book_id)
        self.manager.return_book(issue_id)
        self.assertEqual(self.manager.get_active_issues(), [])
        self.manager.delete_book(book_id)
        self.assertEqual(self.manager.get_all_books(), [])
        self.assertEqual(self.manager.get_member_history(member_id), [])

    def test_delete_unused_book_and_missing_member_history(self) -> None:
        book_id = self.create_book()
        self.manager.delete_book(book_id)
        self.assertEqual(self.manager.get_all_books(), [])
        with self.assertRaises(NotFoundError):
            self.manager.get_member_history(1)


if __name__ == "__main__":
    unittest.main()
