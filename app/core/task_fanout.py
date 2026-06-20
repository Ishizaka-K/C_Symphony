from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import List, Tuple


@dataclass(frozen=True)
class TaskSpec:
    key: str
    title: str
    path: str


def _natural_key(value: str) -> Tuple[Tuple[int, object], ...]:
    parts = re.split(r"(\d+)", value)
    return tuple(
        (0, int(part)) if part.isdigit() else (1, part.casefold())
        for part in parts
    )


def _task_title(path: str, fallback: str) -> str:
    # タイトル抽出は best-effort。読取り失敗（権限・不正エンコーディング）でも
    # fan-out 全体を止めず、key を fallback タイトルにする。
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                match = re.match(r"^#\s+(.+?)\s*$", line)
                if match:
                    return match.group(1)
    except OSError:
        return fallback
    return fallback


def discover_tasks(vault_path: str) -> List[TaskSpec]:
    task_dir = os.path.join(vault_path, "Task")
    if not os.path.isdir(task_dir):
        return []

    filenames = [
        filename
        for filename in os.listdir(task_dir)
        if filename.startswith("Task")
        and filename.endswith(".md")
        and os.path.isfile(os.path.join(task_dir, filename))
    ]
    filenames.sort(key=_natural_key)

    tasks = []
    for filename in filenames:
        key = os.path.splitext(filename)[0]
        path = os.path.join(task_dir, filename)
        tasks.append(
            TaskSpec(
                key=key,
                title=_task_title(path, key),
                path=path,
            )
        )
    return tasks
