"""HTTP integration tests for the local library web application."""

import json
import os
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from models import LibraryManager
from web_app import LibraryHTTPServer


class LibraryWebAppTests(unittest.TestCase):
    """Exercise the web interface against an isolated SQLite database."""

    def setUp(self) -> None:
        """Start the HTTP server on an ephemeral local port."""
        self.temp_dir = tempfile.TemporaryDirectory()
        db_path = os.path.join(self.temp_dir.name, "web_test.db")
        manager = LibraryManager(db_path)
        self.server = LibraryHTTPServer(("127.0.0.1", 0), manager)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        host, port = self.server.server_address
        self.base_url = f"http://{host}:{port}"

    def tearDown(self) -> None:
        """Stop the HTTP server and remove the temporary database."""
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temp_dir.cleanup()

    def request(
        self, path: str, payload: dict[str, object] | None = None
    ) -> tuple[int, dict[str, object] | str]:
        """Make a local GET or JSON POST request and decode its response."""
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        request = Request(self.base_url + path, data=data)
        if data is not None:
            request.add_header("Content-Type", "application/json")
        try:
            response = urlopen(request, timeout=3)
        except HTTPError as exc:
            response = exc
        with response:
            content = response.read()
            content_type = response.headers.get("Content-Type", "")
            body: dict[str, object] | str
            if "application/json" in content_type:
                body = json.loads(content.decode("utf-8"))
            else:
                body = content.decode("utf-8")
            return response.status, body

    def test_dashboard_and_assets_are_served(self) -> None:
        status, page = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn("Library Desk", page)
        self.assertEqual(self.request("/style.css")[0], 200)
        self.assertEqual(self.request("/app.js")[0], 200)

    def test_book_member_issue_and_return_flow(self) -> None:
        status, book = self.request(
            "/api/books",
            {
                "title": "The Hobbit",
                "author": "J. R. R. Tolkien",
                "isbn": "WEB-001",
                "total_copies": "1",
            },
        )
        self.assertEqual(status, 201)
        book_id = book["id"]

        status, member = self.request(
            "/api/members",
            {"name": "Web Reader", "email": "web-reader@example.com"},
        )
        self.assertEqual(status, 201)
        member_id = member["id"]

        status, issue = self.request(
            "/api/issues",
            {"book_id": book_id, "member_id": member_id},
        )
        self.assertEqual(status, 201)
        issue_id = issue["id"]
        active = self.request("/api/issues")[1]
        self.assertEqual(active["data"][0]["issue_id"], issue_id)
        search = self.request("/api/books?q=Hobbit")[1]
        self.assertEqual(search["data"][0]["available_copies"], 0)

        status, _ = self.request("/api/issues/return", {"issue_id": issue_id})
        self.assertEqual(status, 200)
        self.assertEqual(self.request("/api/issues")[1]["data"], [])

    def test_invalid_input_and_unknown_api_have_clear_status(self) -> None:
        status, error = self.request(
            "/api/books",
            {
                "title": "",
                "author": "Reader",
                "isbn": "WEB-002",
                "total_copies": "1",
            },
        )
        self.assertEqual(status, 400)
        self.assertIn("cannot be empty", error["error"])
        self.assertEqual(self.request("/api/not-an-endpoint")[0], 404)


if __name__ == "__main__":
    unittest.main()
