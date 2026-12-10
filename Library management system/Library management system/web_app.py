"""Local web interface for the library management system."""

import json
import logging
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit

from database import DATABASE_PATH
from models import (
    ConflictError,
    LibraryError,
    LibraryManager,
    NotFoundError,
)


MAX_REQUEST_BYTES = 64 * 1024
PROJECT_DIRECTORY = os.path.dirname(os.path.abspath(__file__))
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}


class LibraryHTTPServer(ThreadingHTTPServer):
    """HTTP server that shares one library manager between request handlers."""

    daemon_threads = True

    def __init__(
        self, server_address: tuple[str, int], manager: LibraryManager
    ) -> None:
        """Create a server bound to the supplied address."""
        self.manager = manager
        super().__init__(server_address, LibraryRequestHandler)


class LibraryRequestHandler(BaseHTTPRequestHandler):
    """Serve the static UI and JSON endpoints for library operations."""

    server: LibraryHTTPServer

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        """Send a JSON response with safe local-app headers."""
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path: str) -> None:
        """Serve one allowlisted static asset from the project directory."""
        asset = STATIC_FILES.get(path)
        if asset is None:
            self._send_json(404, {"error": "Page not found."})
            return
        filename, content_type = asset
        try:
            with open(os.path.join(PROJECT_DIRECTORY, filename), "rb") as file:
                body = file.read()
        except OSError:
            logging.exception("Could not read web asset %s", filename)
            self._send_json(500, {"error": "The web interface could not be loaded."})
            return

        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self'; script-src 'self'; "
            "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def _manager(self) -> LibraryManager:
        """Return the manager shared by this server."""
        return self.server.manager

    def do_GET(self) -> None:
        """Handle static page requests and read-only API requests."""
        request = urlsplit(self.path)
        if request.path in STATIC_FILES:
            self._send_file(request.path)
            return
        query = parse_qs(request.query)

        try:
            if request.path == "/api/books":
                search = query.get("q", [""])[0].strip()
                books = (
                    self._manager().search_books(search)
                    if search
                    else self._manager().get_all_books()
                )
                self._send_json(200, {"data": books})
            elif request.path == "/api/members":
                self._send_json(200, {"data": self._manager().get_all_members()})
            elif request.path == "/api/issues":
                self._send_json(200, {"data": self._manager().get_active_issues()})
            elif request.path == "/api/history":
                member_id = self._positive_int(
                    query.get("member_id", [""])[0], "Member ID"
                )
                history = self._manager().get_member_history(member_id)
                self._send_json(200, {"data": history})
            else:
                self._send_json(404, {"error": "API endpoint not found."})
        except NotFoundError as exc:
            self._send_json(404, {"error": str(exc)})
        except (LibraryError, ValueError) as exc:
            self._send_json(400, {"error": str(exc)})
        except Exception:
            logging.exception("Unexpected error handling GET %s", request.path)
            self._send_json(500, {"error": "An unexpected server error occurred."})

    def do_POST(self) -> None:
        """Handle validated JSON requests that change library records."""
        request = urlsplit(self.path)
        try:
            payload = self._read_json()
            manager = self._manager()
            if request.path == "/api/books":
                book_id = manager.add_book(
                    self._required_text(payload, "title"),
                    self._required_text(payload, "author"),
                    self._required_text(payload, "isbn"),
                    self._positive_int(payload.get("total_copies"), "Total copies"),
                )
                self._send_json(
                    201, {"message": f"Book added (ID {book_id}).", "id": book_id}
                )
            elif request.path == "/api/books/delete":
                book_id = self._positive_int(payload.get("book_id"), "Book ID")
                manager.delete_book(book_id)
                self._send_json(200, {"message": "Book deleted."})
            elif request.path == "/api/members":
                member_id = manager.register_member(
                    self._required_text(payload, "name"),
                    self._required_text(payload, "email"),
                )
                self._send_json(
                    201,
                    {
                        "message": f"Member registered (ID {member_id}).",
                        "id": member_id,
                    },
                )
            elif request.path == "/api/issues":
                issue_id = manager.issue_book(
                    self._positive_int(payload.get("book_id"), "Book ID"),
                    self._positive_int(payload.get("member_id"), "Member ID"),
                )
                self._send_json(
                    201,
                    {
                        "message": (
                            f"Book issued (Issue ID {issue_id}); due in 14 days."
                        ),
                        "id": issue_id,
                    },
                )
            elif request.path == "/api/issues/return":
                issue_id = self._positive_int(payload.get("issue_id"), "Issue ID")
                fine = manager.return_book(issue_id)
                self._send_json(
                    200,
                    {
                        "message": f"Book returned. Fine: ₹{fine:.2f}",
                        "fine_amount": fine,
                    },
                )
            else:
                self._send_json(404, {"error": "API endpoint not found."})
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            self._send_json(400, {"error": "Request body must be valid JSON."})
        except OverflowError as exc:
            self._send_json(413, {"error": str(exc)})
        except (TypeError, ValueError) as exc:
            self._send_json(400, {"error": str(exc)})
        except NotFoundError as exc:
            self._send_json(404, {"error": str(exc)})
        except ConflictError as exc:
            self._send_json(409, {"error": str(exc)})
        except LibraryError as exc:
            self._send_json(400, {"error": str(exc)})
        except Exception:
            logging.exception("Unexpected error handling POST %s", request.path)
            self._send_json(500, {"error": "An unexpected server error occurred."})

    def _read_json(self) -> dict[str, Any]:
        """Read a size-limited JSON object from the request body."""
        content_length = self.headers.get("Content-Length", "")
        try:
            size = int(content_length)
        except ValueError as exc:
            raise ValueError("A valid Content-Length header is required.") from exc
        if size < 0:
            raise ValueError("Request size cannot be negative.")
        if size > MAX_REQUEST_BYTES:
            raise OverflowError("Request body is too large.")
        raw_body = self.rfile.read(size)
        payload = json.loads(raw_body.decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Request body must be a JSON object.")
        return payload

    @staticmethod
    def _positive_int(value: Any, label: str) -> int:
        """Parse and validate a positive integer from an API value."""
        if isinstance(value, bool):
            raise ValueError(f"{label} must be a positive whole number.")
        try:
            number = int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{label} must be a positive whole number.") from exc
        if str(number) != str(value).strip() or number < 1:
            raise ValueError(f"{label} must be a positive whole number.")
        return number

    @staticmethod
    def _required_text(payload: dict[str, Any], key: str) -> str:
        """Return a required string field from a JSON object."""
        value = payload.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{key.replace('_', ' ').capitalize()} cannot be empty.")
        return value.strip()


def main() -> None:
    """Start the library web app on the loopback interface."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    manager = LibraryManager(DATABASE_PATH)
    server = LibraryHTTPServer(("127.0.0.1", 8000), manager)
    print("Library Management System is available at http://127.0.0.1:8000")
    print("Press Ctrl+C to stop the server.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping the library web app.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
