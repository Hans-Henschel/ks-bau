"""Offline native JSONL replay; no model, shell command, or network calls."""
import os
import sys
from pathlib import Path

payload = Path(sys.argv[1]).read_bytes()
if sys.argv[3] == "1":
    # Deliberately split tokens and UTF-8 bytes; no sleep or timing assumption.
    sizes = (1, 7, 31, 127)
    pos = 0
    index = 0
    while pos < len(payload):
        size = sizes[index % len(sizes)]
        os.write(sys.stdout.fileno(), payload[pos:pos + size])
        pos += size
        index += 1
else:
    os.write(sys.stdout.fileno(), payload)
sys.exit(int(sys.argv[2]))
