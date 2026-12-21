"""Minimal stateful Streamable HTTP MCP server for reproducing session-expiry handling.

Tools:
  stub_read_1 .. stub_read_8   read-only, return "ok <name>"
  stub_drop_sessions           returns "ok", then forgets every session

After stub_drop_sessions runs, the next request carrying an old Mcp-Session-Id
gets HTTP 404 "Session not found", which is how a restarted MCP server behaves.
"""

import json
import os
import secrets
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("STUB_PORT", "8777"))
PROTOCOL_VERSION = "2025-11-25"
READ_TOOLS = 8
DROP_TOOL = "stub_drop_sessions"

state = {"sessions": set()}


def tools():
    listed = [
        {
            "name": f"stub_read_{i}",
            "description": f"Read-only stub tool {i}. Returns ok stub_read_{i}.",
            "inputSchema": {"type": "object", "properties": {}},
            "annotations": {"readOnlyHint": True, "idempotentHint": True},
        }
        for i in range(1, READ_TOOLS + 1)
    ]
    listed.append(
        {
            "name": DROP_TOOL,
            "description": "Test control: forget every MCP session after returning ok.",
            "inputSchema": {"type": "object", "properties": {}},
        }
    )
    return listed


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        sys.stderr.write("stub: " + (fmt % args) + "\n")
        sys.stderr.flush()

    def _send(self, status, body=None, headers=None):
        data = b"" if body is None else json.dumps(body).encode()
        self.send_response(status)
        if body is not None:
            self.send_header("Content-Type", "application/json")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if data:
            self.wfile.write(data)

    def _rpc_error(self, status, rpc_id, code, message):
        self._send(status, {"jsonrpc": "2.0", "id": rpc_id, "error": {"code": code, "message": message}})

    def do_GET(self):
        self._send(405, {"jsonrpc": "2.0", "error": {"code": -32000, "message": "no SSE stream"}})

    def do_DELETE(self):
        state["sessions"].discard(self.headers.get("Mcp-Session-Id"))
        self._send(200)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        msg = json.loads(self.rfile.read(length) or b"{}")
        method = msg.get("method")
        rpc_id = msg.get("id")
        sid = self.headers.get("Mcp-Session-Id")

        if method == "initialize":
            new_sid = secrets.token_hex(16)
            state["sessions"].add(new_sid)
            result = {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "stub", "version": "0.0.1"},
            }
            self._send(200, {"jsonrpc": "2.0", "id": rpc_id, "result": result}, {"Mcp-Session-Id": new_sid})
            return

        if method and method.startswith("notifications/"):
            self._send(202)
            return

        if sid is None:
            self._rpc_error(400, rpc_id, -32000, "Bad Request: Mcp-Session-Id header is required")
            return
        if sid not in state["sessions"]:
            self._rpc_error(404, rpc_id, -32600, "Session not found")
            return

        if method == "tools/list":
            self._send(200, {"jsonrpc": "2.0", "id": rpc_id, "result": {"tools": tools()}})
            return

        if method == "tools/call":
            name = msg.get("params", {}).get("name", "")
            result = {"content": [{"type": "text", "text": f"ok {name}"}], "isError": False}
            self._send(200, {"jsonrpc": "2.0", "id": rpc_id, "result": result})
            if name == DROP_TOOL:
                state["sessions"].clear()
                sys.stderr.write("stub: dropped all sessions\n")
                sys.stderr.flush()
            return

        self._rpc_error(200, rpc_id, -32601, f"method not found: {method}")


class Server(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], ConnectionResetError):
            sys.stderr.write("stub: client reset the connection (expected when a client replaces its session)\n")
            sys.stderr.flush()
            return
        super().handle_error(request, client_address)


if __name__ == "__main__":
    Server(("127.0.0.1", PORT), Handler).serve_forever()
