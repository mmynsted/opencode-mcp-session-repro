#!/bin/sh
# Reproduce OpenCode's handling of a Streamable HTTP session that the server forgot.
# Runs one headless OpenCode session with two parallel batches, separated by a
# session drop. Costs one model call per run.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
port="${STUB_PORT:-8777}"
out="$here/run-output.txt"

STUB_PORT="$port" python3 "$here/stub_server.py" > "$here/stub.log" 2>&1 &
stub_pid=$!
trap 'kill "$stub_pid" 2>/dev/null || true' EXIT
sleep 1

prompt='Do these steps in order and do not call any other tools.
1. Call stub_read_1 through stub_read_8 in one parallel batch (a single message with eight tool calls). Wait for all of them to finish.
2. Call stub_drop_sessions once, by itself.
3. Call stub_read_1 through stub_read_8 again in one parallel batch (a single message with eight tool calls). Wait for all of them to finish.
4. Report each of the 16 results as "ok" or the exact error text. Do not retry any failed call.'

OPENCODE_CONFIG="$here/opencode.json" opencode run --standalone --auto --model openrouter/anthropic/claude-haiku-5.5 --title "mcp-session-repro" "$prompt" > "$out" 2>&1 || true

echo "Output: $out"
echo "Stub log: $here/stub.log"
echo "Expected: at least one call in batch 2 fails with 'interrupted when the connection was replaced'."
