"""Serve the local Text-to-SQL workspace and its JSON API."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

from sample_data import build_sample
from textsql import MAX_QUESTION, ModelError, Ollama, QueryError, describe_tables, execute_preview

WEB = Path(__file__).resolve().parent / "web"
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}
DEMO_QUESTIONS = [
    "How many completed orders are there?",
    "Which products sold the most units in completed orders?",
    "Show total completed order revenue by customer city, in dollars.",
]


class Workspace:
    def __init__(self, path, model, is_demo):
        self.path = path
        self.model = model
        self.schema = describe_tables(path)
        self.examples = DEMO_QUESTIONS if is_demo else []

    def metadata(self):
        return {
            "database": self.path.name, "model": self.model.model, "tables": self.schema,
            "examples": self.examples,
        }

    def answer(self, question):
        sql, explanation = self.model.translate(self.schema, question)
        if not sql:
            return 422, {"error": explanation}
        try:
            result = execute_preview(self.path, sql)
        except QueryError as exc:
            return 422, {"error": "SQLite could not run the proposed query.", "detail": str(exc), "sql": sql}
        return 200, {"sql": sql, "explanation": explanation, **result}


class RequestHandler(BaseHTTPRequestHandler):
    def respond(self, status, mime, data):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
        )
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, status, payload):
        self.respond(status, "application/json; charset=utf-8", json.dumps(payload).encode())

    def valid_host(self):
        port = self.server.server_port
        return self.headers.get("Host") in {f"127.0.0.1:{port}", f"localhost:{port}"}

    def do_GET(self):
        if not self.valid_host():
            self.send_json(403, {"error": "Open the app using its localhost URL."})
        elif self.path == "/api/schema":
            self.send_json(200, self.server.workspace.metadata())
        elif self.path in ASSETS:
            filename, mime = ASSETS[self.path]
            self.respond(200, mime, (WEB / filename).read_bytes())
        else:
            self.send_json(404, {"error": "This route does not exist."})

    def do_POST(self):
        origin = self.headers.get("Origin")
        if not self.valid_host() or (origin and origin != "http://" + self.headers["Host"]):
            self.send_json(403, {"error": "The request must come from the local app."})
            return
        if self.path != "/api/query":
            self.send_json(404, {"error": "This route does not exist."})
            return
        if self.headers.get_content_type() != "application/json":
            self.send_json(415, {"error": "Send an application/json request."})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 16_000:
                raise ValueError("Invalid request size.")
            self.connection.settimeout(10)
            data = json.loads(self.rfile.read(size))
            question = data["question"].strip()
            if not question or len(question) > MAX_QUESTION:
                raise ValueError("Invalid question length.")
        except (ValueError, TypeError, KeyError, AttributeError, OSError):
            self.send_json(400, {"error": f"Provide a question of 1 to {MAX_QUESTION} characters."})
            return

        try:
            status, payload = self.server.workspace.answer(question)
        except ModelError as exc:
            status, payload = 502, {"error": str(exc)}
        self.send_json(status, payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, help="Path to a SQLite file. Defaults to a fictional sample.")
    parser.add_argument("--port", type=int, default=8000, help="Local web server port.")
    parser.add_argument("--model", default="qwen2.5-coder:3b", help="Name of an installed Ollama model.")
    parser.add_argument("--ollama-port", type=int, default=11434, help="Local Ollama API port.")
    args = parser.parse_args()

    with TemporaryDirectory(prefix="textsql-") as temp:
        try:
            path = args.db if args.db else Path(temp) / "studio-orders.sqlite"
            if args.db is None:
                build_sample(path)
            workspace = Workspace(path, Ollama(args.model, args.ollama_port), args.db is None)
            server = ThreadingHTTPServer(("127.0.0.1", args.port), RequestHandler)
        except (sqlite3.Error, OSError, ValueError) as exc:
            parser.exit(1, f"Could not start workspace: {exc}\n")
        with server:
            server.workspace = workspace
            print(f"Text-to-SQL Studio is running at http://127.0.0.1:{server.server_port}", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
