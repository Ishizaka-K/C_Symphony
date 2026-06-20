from __future__ import annotations

import json
from typing import Any, Dict, List


def build_args(vault_path: str, base_flags: List[str]) -> List[str]:
    return ["-p"] + list(base_flags) + ["--add-dir", vault_path]


def user_message_line(text: str) -> bytes:
    payload = {"type": "user", "message": {"role": "user", "content": text}}
    return (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")


def decide_status(force_stopped: bool, exit_code: int) -> str:
    if force_stopped:
        return "cancelled"
    if exit_code == 0:
        return "completed"
    return "failed"


def parse_stream_json(line: str) -> Dict[str, Any]:
    text = line.rstrip("\r\n")
    try:
        value = json.loads(text)
    except (TypeError, ValueError):
        return {"type": "raw", "text": text}
    if isinstance(value, dict):
        return value
    return {"type": "raw", "text": text}
