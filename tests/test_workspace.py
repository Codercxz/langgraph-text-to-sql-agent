from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sqlite3
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from sample_data import build_sample
from server import RequestHandler, Workspace
from textsql import Ollama, QueryError, describe_tables, execute_preview


@contextmanager
def running(handler, **settings):
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        for name, value in settings.items():
            setattr(server, name, value)
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()


class TestModel(BaseHTTPRequestHandler):
    def do_POST(self):
        self.server.last_request = (
            self.path,
            json.loads(self.rfile.read(int(self.headers["Content-Length"]))),
        )
        self.send_response(self.server.status)
        self.end_headers()
        self.wfile.write(json.dumps({"message": {"content": self.server.answer}}).encode())

    def log_message(self, *args):
        pass


class QuietWorkspace(RequestHandler):
    def log_message(self, *args):
        pass


class TextToSQLTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.database = Path(temp.name) / "sample ?space.sqlite"
        build_sample(self.database)

    def test_preview_supports_joins_and_quoted_paths(self):
        result = execute_preview(self.database, """
            WITH completed AS (SELECT * FROM orders WHERE status = 'completed')
            SELECT c.name, count(*) AS orders
            FROM completed AS o JOIN customers AS c ON c.id = o.customer_id
            GROUP BY c.id ORDER BY orders DESC, c.name
        """)
        self.assertEqual(result["columns"], ["name", "orders"])
        self.assertEqual(result["rows"], [["Mina Torres", 2], ["Alex Vega", 1], [
            "Riley Chen", 1
        ], ["Sam Okafor", 1]])

    def test_preview_can_read_view_and_unusual_table_name(self):
        with sqlite3.connect(self.database) as db:
            db.execute('CREATE TABLE "Sales & Tax" ("Total $" INTEGER)')
            db.execute('CREATE VIEW "Tax Summary" AS SELECT "Total $" FROM "Sales & Tax"')
            db.execute('INSERT INTO "Sales & Tax" VALUES (12)')
        schema = {entry["name"]: entry["columns"] for entry in describe_tables(self.database)}
        self.assertEqual(schema["Sales & Tax"][0]["name"], "Total $")
        self.assertEqual(execute_preview(self.database, 'SELECT * FROM "Tax Summary"')["rows"], [[12]])

    def test_preview_rejects_mutation_and_multiple_statements(self):
        statements = [
            "DELETE FROM orders",
            "WITH x AS (SELECT 1) UPDATE orders SET status = 'lost'",
            "PRAGMA user_version = 4",
            "SELECT 1; SELECT 2",
        ]
        for statement in statements:
            with self.subTest(statement=statement), self.assertRaises(QueryError):
                execute_preview(self.database, statement)
        self.assertEqual(execute_preview(self.database, "SELECT count(*) FROM orders")["rows"], [[7]])

    def test_preview_reports_row_limit(self):
        result = execute_preview(self.database, """
            WITH RECURSIVE series(n) AS (
                VALUES (1) UNION ALL SELECT n + 1 FROM series WHERE n < 120
            )
            SELECT n FROM series
        """)
        self.assertEqual(len(result["rows"]), 100)
        self.assertTrue(result["truncated"])

    def test_http_pipeline_and_schema(self):
        reply = json.dumps({
            "sql": "SELECT COUNT(*) AS total FROM orders WHERE status = 'completed'",
            "explanation": "Counts the completed orders.",
        })
        with running(TestModel, answer=reply, status=200) as model:
            workspace = Workspace(self.database, Ollama("test-model", model.server_port), True)
            with running(QuietWorkspace, workspace=workspace) as app:
                base = f"http://127.0.0.1:{app.server_port}"
                with urlopen(base + "/api/schema", timeout=3) as response:
                    schema = json.load(response)
                request = Request(
                    base + "/api/query",
                    data=json.dumps({"question": "How many completed orders?"}).encode(),
                    headers={"Content-Type": "application/json", "Origin": base},
                )
                with urlopen(request, timeout=3) as response:
                    result = json.load(response)

        self.assertEqual(result["rows"], [[5]])
        self.assertEqual(result["explanation"], "Counts the completed orders.")
        self.assertEqual({table["name"] for table in schema["tables"]}, {
            "customers", "products", "orders", "order_items",
        })
        path, payload = model.last_request
        self.assertEqual(path, "/api/chat")
        self.assertEqual(payload["model"], "test-model")
        self.assertEqual(payload["format"]["type"], "object")
        prompt = json.loads(payload["messages"][1]["content"])
        self.assertEqual(prompt["question"], "How many completed orders?")
        self.assertNotIn("Mina Torres", str(prompt))

    def test_bad_http_input_and_model_reply(self):
        with running(TestModel, answer="invalid JSON", status=200) as model:
            work = Workspace(self.database, Ollama("test-model", model.server_port), False)
            with running(QuietWorkspace, workspace=work) as app:
                url = f"http://127.0.0.1:{app.server_port}/api/query"
                for body, origin, code in [
                    ({"question": ""}, None, 400),
                    ({"question": "test"}, "https://external.example", 403),
                    ({"question": "test"}, None, 502),
                ]:
                    with self.subTest(code=code):
                        headers = {"Content-Type": "application/json"}
                        if origin is not None:
                            headers["Origin"] = origin
                        request = Request(url, data=json.dumps(body).encode(), headers=headers)
                        with self.assertRaises(HTTPError) as error:
                            urlopen(request, timeout=3)
                        with error.exception as response:
                            self.assertEqual(response.code, code)
                            self.assertTrue(json.load(response)["error"])


if __name__ == "__main__":
    unittest.main()
