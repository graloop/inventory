#!/usr/bin/env bash
# Starts a throwaway Inventory with three fake unread boards, to try the Claude extension in
# Chrome on. Nothing real is touched: the data lives in a temporary folder that is deleted when
# you press Ctrl+C. Open the address it prints, then give the extension the prompt it shows.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORT="${PORT:-8001}"
export DATA_DIR="$(mktemp -d)"
cd "$ROOT_DIR/backend"

.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port "$PORT" --log-level warning &
SERVER=$!
trap 'kill "$SERVER" 2>/dev/null; rm -rf "$DATA_DIR"' EXIT

for _ in $(seq 50); do
  curl -sf "http://127.0.0.1:$PORT/api/health" >/dev/null && break
  sleep 0.2
done

for name in a4988 ams1117 atmega328; do
  curl -sf -F "name=Fake board $name" -F "files=@tests/fixtures/fake-$name.jpg" \
    "http://127.0.0.1:$PORT/api/boards" >/dev/null
done

cat <<TEXT

Three fake unread boards are ready. Open this in Chrome:
  http://127.0.0.1:$PORT/?unread=1

Then ask the Claude extension:
  Read every unread board. On each one, look at all the photos, add one row per part you can
  read (marking, part number, type, short description, quantity), tick "needs review" when
  unsure, then press "Save and next" until none are left.

Ctrl+C stops it and deletes the fake data.
TEXT
wait "$SERVER"
