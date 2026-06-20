from __future__ import annotations

import json

from app.core.skill_protocol import build_args, decide_status, parse_stream_json, user_message_line


def test_build_args_includes_p_and_omits_slash() -> None:
    args = build_args("/vault/project", ["--input-format", "stream-json"])

    assert args == ["-p", "--input-format", "stream-json", "--add-dir", "/vault/project"]
    assert "/task-planner-reviewer" not in args


def test_user_message_line_returns_stream_json_bytes() -> None:
    raw = user_message_line("設計して")

    assert isinstance(raw, bytes)
    assert raw.endswith(b"\n")
    payload = json.loads(raw.decode("utf-8"))
    assert payload == {"type": "user", "message": {"role": "user", "content": "設計して"}}


def test_decide_status() -> None:
    assert decide_status(force_stopped=True, exit_code=143) == "cancelled"
    assert decide_status(force_stopped=False, exit_code=0) == "completed"
    assert decide_status(force_stopped=False, exit_code=1) == "failed"


def test_parse_stream_json_returns_dict_or_raw() -> None:
    assert parse_stream_json('{"type":"assistant","message":"ok"}\n') == {
        "type": "assistant",
        "message": "ok",
    }
    assert parse_stream_json("not json\n") == {"type": "raw", "text": "not json"}
    assert parse_stream_json("[1,2,3]\n") == {"type": "raw", "text": "[1,2,3]"}
