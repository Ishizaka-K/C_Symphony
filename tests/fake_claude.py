#!/usr/bin/env python3
from __future__ import annotations

import json
import sys


def _content_text(content) -> str:
    if isinstance(content, str):
        return content
    return json.dumps(content, ensure_ascii=False)


def _emit(payload) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main() -> int:
    if "--input-format" in sys.argv:
        index = sys.argv.index("--input-format")
        if index + 1 >= len(sys.argv) or sys.argv[index + 1] != "stream-json":
            sys.stderr.write("fake_claude.py supports only --input-format stream-json\n")
            return 2

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            data = json.loads(line)
        except ValueError:
            continue
        if data.get("type") != "user":
            continue
        message = data.get("message") or {}
        text = _content_text(message.get("content", ""))
        _emit({"type": "assistant", "message": {"content": "echo: " + text}})
        _emit({"type": "result", "subtype": "success", "is_error": False, "result": "echo: " + text})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
