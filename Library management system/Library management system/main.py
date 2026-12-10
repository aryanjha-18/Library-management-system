"""Interactive command-line interface for the library management system."""

from typing import Any, Callable

from models import ConflictError, LibraryError, LibraryManager


def _read_nonempty(prompt: str) -> str:
    """Read a non-empty string, prompting again after invalid input."""
    while True:
        value = input(prompt).strip()
        if value:
            return value
        print("Please enter a value; it cannot be blank.")


def _read_positive_int(prompt: str) -> int:
    """Read a positive whole number without allowing input errors to escape."""
    while True:
        value = input(prompt).strip()
        try:
            number = int(value)
        except ValueError:
            print("Please enter a valid whole number.")
            continue
        if number < 1:
            print("Please enter a number greater than zero.")
            continue
        return number


def _print_table(
    rows: list[dict[str, Any]], columns: list[tuple[str, str]]
) -> None:
    """Print dictionaries as a neatly aligned text table."""
    if not rows:
        print("No records found.")
        return
    headers = [header for header, _ in columns]
    values = [
        [
            str(row.get(key, "") if row.get(key) is not None else "-")
            for _, key in columns
        ]
        for row in rows
    ]
    widths = [
        max(len(headers[index]), *(len(row[index]) for row in values))
        for index in range(len(headers))
    ]
    print(
        " | ".join(
            headers[index].ljust(widths[index]) for index in range(len(headers))
        )
    )
    print("-+-".join("-" * width for width in widths))
    for row in values:
        print(
            " | ".join(row[index].ljust(widths[index]) for index in range(len(headers)))
        )


def _run_action(action: Callable[[], None]) -> None:
    """Run one menu operation and report expected errors without exiting."""
    try:
        action()
    except (LibraryError, ValueError) as exc:
        print(f"Error: {exc}")


def _add_book(manager: LibraryManager) -> None:
    book_id = manager.add_book(
        _read_nonempty("Title: "),
        _read_nonempty("Author: "),
        _read_nonempty("ISBN: "),
        _read_positive_int("Total copies: "),
    )
    print(f"Book added successfully (ID {book_id}).")


def _search_books(manager: LibraryManager) -> None:
    rows = manager.search_books(_read_nonempty("Search title, author, or ISBN: "))
    _print_table(
        rows,
        [
            ("ID", "book_id"),
            ("Title", "title"),
            ("Author", "author"),
            ("ISBN", "isbn"),
            ("Total", "total_copies"),
            ("Available", "available_copies"),
        ],
    )


def _delete_book(manager: LibraryManager) -> None:
    manager.delete_book(_read_positive_int("Book ID to delete: "))
    print("Book deleted successfully.")


def _register_member(manager: LibraryManager) -> None:
    member_id = manager.register_member(
        _read_nonempty("Name: "), _read_nonempty("Email: ")
    )
    print(f"Member registered successfully (ID {member_id}).")


def _view_members(manager: LibraryManager) -> None:
    _print_table(
        manager.get_all_members(),
        [
            ("ID", "member_id"),
            ("Name", "name"),
            ("Email", "email"),
            ("Joined", "joined_date"),
        ],
    )


def _view_member_history(manager: LibraryManager) -> None:
    rows = manager.get_member_history(_read_positive_int("Member ID: "))
    _print_table(
        rows,
        [
            ("Issue ID", "issue_id"),
            ("Book", "book_title"),
            ("Issued", "issue_date"),
            ("Due", "due_date"),
            ("Returned", "return_date"),
            ("Fine (₹)", "fine_amount"),
        ],
    )


def _issue_book(manager: LibraryManager) -> None:
    issue_id = manager.issue_book(
        _read_positive_int("Book ID: "), _read_positive_int("Member ID: ")
    )
    print(f"Book issued successfully (Issue ID {issue_id}); due in 14 days.")


def _return_book(manager: LibraryManager) -> None:
    fine = manager.return_book(_read_positive_int("Issue ID to return: "))
    print(f"Book returned successfully. Fine: ₹{fine:.2f}")


def _view_active_issues(manager: LibraryManager) -> None:
    _print_table(
        manager.get_active_issues(),
        [
            ("Issue ID", "issue_id"),
            ("Book Title", "book_title"),
            ("Member Name", "member_name"),
            ("Issue Date", "issue_date"),
            ("Due Date", "due_date"),
        ],
    )


def main() -> None:
    """Run the menu until the user chooses to exit."""
    manager = LibraryManager()
    actions: dict[str, tuple[str, Callable[[LibraryManager], None]]] = {
        "1": ("Add a book", _add_book),
        "2": ("Search books", _search_books),
        "3": ("View all books", lambda library: _print_table(
            library.get_all_books(),
            [
                ("ID", "book_id"),
                ("Title", "title"),
                ("Author", "author"),
                ("ISBN", "isbn"),
                ("Total", "total_copies"),
                ("Available", "available_copies"),
            ],
        )),
        "4": ("Delete a book", _delete_book),
        "5": ("Register a member", _register_member),
        "6": ("View all members", _view_members),
        "7": ("View member borrowing history", _view_member_history),
        "8": ("Issue a book", _issue_book),
        "9": ("Return a book", _return_book),
        "10": ("View active issues", _view_active_issues),
    }
    while True:
        print("\n=== Library Management System ===")
        for choice, (label, _) in actions.items():
            print(f"{choice}. {label}")
        print("0. Exit")
        choice = input("Choose an option: ").strip()
        if choice == "0":
            print("Goodbye.")
            break
        selected = actions.get(choice)
        if selected is None:
            print("Invalid choice. Select a number from the menu.")
            continue
        _run_action(lambda: selected[1](manager))


if __name__ == "__main__":
    main()
