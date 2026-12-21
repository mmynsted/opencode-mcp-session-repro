# opencode-mcp-session-repro

Reproduces how OpenCode handles a Streamable HTTP MCP session that the server
has forgotten. A batch of parallel tool calls fails partway through when the
session is dropped and recovered.

The harness is a stateful MCP server (`stub_server.py`) with eight read-only
tools and one control tool that forgets every session. `run.sh` starts the
server, runs one headless OpenCode session, and stops the server.

## Run

Requirements: `python3` and `opencode` on `PATH`, plus an OpenRouter key in
OpenCode. Each run makes one model call to `openrouter/anthropic/claude-haiku-5.5`,
which is pinned so results are comparable across machines.

```sh
./run.sh
```

The transcript is written to `run-output.txt`, and the server log to `stub.log`.

## Expected result

Batch 1 succeeds. After `stub_drop_sessions`, the next request gets HTTP 404.
OpenCode reconnects, and at least one call in batch 2 fails with:

```text
MCP tool "stub_read_N" on server "stub" was interrupted when the connection was replaced.
```

The failure is intermittent in which call it hits, but it is reproducible in
the batch. The same run should show the sibling calls failing while the call
that saw the 404 recovers.

## Notes

- The server speaks protocol version `2025-11-25`. OpenCode still logs a
  "server speaks an older protocol" warning for it. The warning does not affect
  the session-recovery behavior under test.
- The config in `opencode.json` points only at `127.0.0.1:8777`.
- The run uses `--standalone`, so it does not depend on a background OpenCode
  service.
- Failures reproduced on OpenCode 2.6.6. Record the version when you report a
  result.
- The `plan` agent adds its own analysis after the results table. Judge the
  result from the table, which lists every call and its status.
