# Library Management System

A library application built with Python and SQLite. It includes a browser-based
local dashboard and a command-line interface, with no third-party dependencies.
Database operations use parameterized SQL.

## Features

- Add, search, list, and delete books.
- Register members, list members, and view borrowing history.
- Issue books for 14 days and prevent borrowing when no copies are available
  or when the same member already has that book checked out.
- Return books by issue ID. Late returns are charged ₹10 per overdue day.
- View active loans with book and member names.
- Validate menu input and report expected errors without terminating the menu.
- Use a responsive local web dashboard for book, member, and loan management.

## Database schema

The database contains three normalized tables:

- `books`: title, author, unique ISBN, total copies, and available copies.
- `members`: name, unique email, and joined date.
- `issued_books`: book/member foreign keys, issue and due dates, optional return
  date, and fine amount. Foreign-key enforcement is enabled on each connection.

Returned borrowing history is retained unless its book is deleted. A book with
an active loan cannot be deleted. Deleting a book also deletes its associated
issue-history rows to preserve the foreign-key relationship.

The application creates `library.db` alongside `database.py` on first run.
Tests use isolated temporary databases and do not modify that file.

## Requirements and setup

- Python 3.10 or newer
- No package installation required

Run the application from the project directory:

```powershell
python web_app.py
```

Then open `http://127.0.0.1:8000` in your browser. The web server binds to the
local machine only. Stop it with Ctrl+C in the terminal.

The original command-line interface is still available:

```powershell
python main.py
```

Run the test suite:

```powershell
python -m unittest test_library.py
```
