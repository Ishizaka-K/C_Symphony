from __future__ import annotations

import os

from app.core.task_fanout import discover_tasks


def _write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def test_discover_tasks_natural_sort_and_title(tmp_path) -> None:
    vault = tmp_path / "Product"
    task_dir = vault / "Task"
    _write(str(task_dir / "Task1.md"), "# 認証基盤\n\n本文\n")
    _write(str(task_dir / "Task2.md"), "## サブ\n# 状態管理\n")  # 先頭の `# ` を採用
    _write(str(task_dir / "Task10.md"), "本文のみ（見出し無し）\n")
    _write(str(task_dir / "00_plan.md"), "# 計画（対象外）\n")

    tasks = discover_tasks(str(vault))

    # Task2 < Task10 の自然順。00_plan.md は除外。
    assert [task.key for task in tasks] == ["Task1", "Task2", "Task10"]
    assert tasks[0].title == "認証基盤"
    assert tasks[1].title == "状態管理"
    # 見出しが無ければ key をタイトルにフォールバック。
    assert tasks[2].title == "Task10"
    assert tasks[2].path.endswith("Task10.md")


def test_discover_tasks_returns_empty_without_task_dir(tmp_path) -> None:
    assert discover_tasks(str(tmp_path / "NoSuchVault")) == []
