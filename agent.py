import csv
import json
import os
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse


HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8080"))
CSV_PATH = Path(os.getenv("CSV_PATH", "data.csv"))


def read_name() -> str:
    with CSV_PATH.open(newline="", encoding="utf-8") as csv_file:
        rows = csv.DictReader(csv_file)
        first_row = next(rows, None)

    if not first_row or not first_row.get("name"):
        raise ValueError(f"{CSV_PATH} must contain a 'name' column with at least one row.")

    return first_row["name"]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def text_part(text: str) -> dict:
    return {"kind": "text", "text": text}


def message(role: str, text: str, task_id: str, context_id: str) -> dict:
    return {
        "kind": "message",
        "messageId": str(uuid.uuid4()),
        "taskId": task_id,
        "contextId": context_id,
        "role": role,
        "parts": [text_part(text)],
    }


def completed_task(name: str, user_message: dict | None = None) -> dict:
    task_id = str(uuid.uuid4())
    context_id = (user_message or {}).get("contextId") or str(uuid.uuid4())
    agent_message = message("agent", name, task_id, context_id)

    history = []
    if user_message:
        history.append(user_message)
    history.append(agent_message)

    return {
        "id": task_id,
        "contextId": context_id,
        "kind": "task",
        "status": {
            "state": "completed",
            "timestamp": utc_now(),
            "message": agent_message,
        },
        "artifacts": [
            {
                "artifactId": str(uuid.uuid4()),
                "name": "csv-name",
                "description": "The name read from data.csv.",
                "parts": [text_part(name)],
            }
        ],
        "history": history,
    }


class A2AHandler(BaseHTTPRequestHandler):
    server_version = "CsvNameA2A/1.0"

    def do_GET(self) -> None:
        path = urlparse(self.path).path

        if path == "/.well-known/agent-card.json":
            self.write_json(self.agent_card())
            return

        if path == "/health":
            self.write_json({"status": "ok"})
            return

        self.write_json({"error": "not found"}, status=404)

    def do_POST(self) -> None:
        path = urlparse(self.path).path

        if path != "/a2a":
            self.write_json({"error": "not found"}, status=404)
            return

        try:
            request = self.read_json_body()
            response = self.handle_rpc(request)
            self.write_json(response)
        except Exception as exc:
            self.write_json(
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32603, "message": str(exc)},
                },
                status=500,
            )

    def handle_rpc(self, request: dict) -> dict:
        request_id = request.get("id")

        if request.get("jsonrpc") != "2.0":
            return self.rpc_error(request_id, -32600, "Invalid JSON-RPC version.")

        method = request.get("method")

        if method == "message/send":
            params = request.get("params") or {}
            incoming_message = params.get("message") or {}
            name = read_name()
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": completed_task(name, incoming_message),
            }

        if method == "agent/getAuthenticatedExtendedCard":
            return {"jsonrpc": "2.0", "id": request_id, "result": self.agent_card()}

        return self.rpc_error(request_id, -32601, f"Method not found: {method}")

    def agent_card(self) -> dict:
        base_url = self.public_base_url()
        endpoint = f"{base_url}/a2a"

        return {
            "protocolVersion": "0.3.0",
            "name": "CSV Name Agent",
            "description": "Reads the first name from a CSV file and returns it.",
            "url": endpoint,
            "preferredTransport": "JSONRPC",
            "additionalInterfaces": [{"url": endpoint, "transport": "JSONRPC"}],
            "provider": {
                "organization": "Local Demo",
                "url": base_url,
            },
            "version": "1.0.0",
            "capabilities": {
                "streaming": False,
                "pushNotifications": False,
                "stateTransitionHistory": False,
            },
            "defaultInputModes": ["text/plain", "application/json"],
            "defaultOutputModes": ["text/plain", "application/json"],
            "skills": [
                {
                    "id": "read-csv-name",
                    "name": "Read CSV Name",
                    "description": "Fetches the first value from the name column in data.csv and returns it.",
                    "tags": ["csv", "name", "lookup"],
                    "examples": [
                        "What name is in the CSV file?",
                        "Fetch the name from the CSV.",
                    ],
                    "inputModes": ["text/plain", "application/json"],
                    "outputModes": ["text/plain", "application/json"],
                }
            ],
            "supportsAuthenticatedExtendedCard": False,
        }

    def public_base_url(self) -> str:
        configured_url = os.getenv("PUBLIC_BASE_URL")
        if configured_url:
            return configured_url.rstrip("/")

        proto = self.headers.get("X-Forwarded-Proto", "http")
        host = self.headers.get("X-Forwarded-Host") or self.headers.get("Host")
        return f"{proto}://{host}".rstrip("/")

    def read_json_body(self) -> dict:
        content_length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(content_length)
        return json.loads(raw_body.decode("utf-8"))

    def write_json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    @staticmethod
    def rpc_error(request_id, code: int, message_text: str) -> dict:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": code, "message": message_text},
        }

    def log_message(self, format: str, *args) -> None:
        print(f"[{utc_now()}] {self.address_string()} {format % args}")


def main() -> None:
    server = ThreadingHTTPServer((HOST, PORT), A2AHandler)
    print(f"CSV Name A2A agent running on http://localhost:{PORT}")
    print(f"Agent card: http://localhost:{PORT}/.well-known/agent-card.json")
    print(f"A2A endpoint: http://localhost:{PORT}/a2a")
    server.serve_forever()


if __name__ == "__main__":
    main()
