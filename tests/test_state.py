from __future__ import annotations

import json
import os
import threading

import pytest

from app.core.config_paths import executions_dir, state_file
from app.core.models import ExecutionStatus, ItemStatus
from app.core.state import StateError, StateManager


def test_create_project_writes_state_and_vault_task_dir(tmp_path, monkeypatch) -> None:
    home = tmp_path / "home"
    vault = tmp_path / "vault"
    monkeypatch.setenv("CLAUDE_SYMPHONY_HOME", str(home))
    monkeypatch.setenv("CLAUDE_SYMPHONY_VAULT_ROOT", str(vault))
    manager = StateManager()

    project = manager.create_project("SampleApp", project_id="proj_sample")

    assert project.id == "proj_sample"
    assert os.path.isfile(state_file(project.id, str(home)))
    assert os.path.isdir(vault / "SampleApp" / "Task")
    assert os.path.isdir(executions_dir(project.id, str(home)))
    loaded = manager.load(project.id)
    assert loaded["project"]["name"] == "SampleApp"


def test_item_crud_execution_status_and_log(tmp_path) -> None:
    manager = StateManager(home=str(tmp_path / "home"), vault_root=str(tmp_path / "vault"))
    project = manager.create_project("Proj", project_id="proj")
    item = manager.add_item(project.id, "Task1", "todo", "task-planner", item_id="item1")

    assert item.status == ItemStatus.PENDING.value
    assert manager.get_item("item1").title == "Task1"

    updated = manager.update_item("item1", {"column": "doing", "metadata": {"priority": "high"}})
    assert updated.column == "doing"
    assert updated.metadata == {"priority": "high"}

    execution = manager.update_execution_status("item1", ExecutionStatus.STARTING.value)
    assert execution.status == ExecutionStatus.STARTING.value
    assert manager.get_item("item1").status == ItemStatus.IN_PROGRESS.value

    manager.update_execution_status("item1", ExecutionStatus.RUNNING.value)
    record = manager.append_log("item1", {"type": "assistant", "text": "ok"})
    assert record["type"] == "assistant"

    manager.update_execution_status("item1", ExecutionStatus.COMPLETED.value, exit_code=0)
    assert manager.get_item("item1").status == ItemStatus.COMPLETED.value
    state = manager.load(project.id)
    assert state["executions"][0]["completed_at"]
    assert state["executions"][0]["exit_code"] == 0

    log_path = os.path.join(executions_dir(project.id, manager.home), "%s.log" % execution.id)
    with open(log_path, "r", encoding="utf-8") as handle:
        lines = [json.loads(line) for line in handle]
    assert lines[0]["text"] == "ok"

    manager.delete_item("item1")
    assert manager.get_items(project.id) == []
    with pytest.raises(StateError):
        manager.get_item("item1")


def _write_task(vault_task_dir: str, name: str, text: str) -> None:
    os.makedirs(vault_task_dir, exist_ok=True)
    with open(os.path.join(vault_task_dir, name), "w", encoding="utf-8") as handle:
        handle.write(text)


def test_create_items_from_tasks_is_idempotent(tmp_path) -> None:
    home = tmp_path / "home"
    vault = tmp_path / "vault"
    manager = StateManager(home=str(home), vault_root=str(vault))
    project = manager.create_project("Prod", project_id="proj")
    parent = manager.add_item(project.id, "分解", "breakdown", "task-planner", item_id="parent")

    task_dir = os.path.join(project.vault_path, "Task")
    _write_task(task_dir, "Task1.md", "# 認証\n")
    _write_task(task_dir, "Task2.md", "# 状態\n")

    created = manager.create_items_from_tasks(parent.id, "implementation", "harness-implement")

    assert [item.title for item in created] == ["認証", "状態"]
    for item in created:
        assert item.column == "implementation"
        assert item.skill_type == "harness-implement"
        assert item.metadata["source_item_id"] == "parent"
    assert {item.metadata["task_key"] for item in created} == {"Task1", "Task2"}

    # 再実行しても重複生成しない（冪等）。
    again = manager.create_items_from_tasks(parent.id, "implementation", "harness-implement")
    assert again == []

    # 親 + 子2件のみ。
    titles = sorted(item.title for item in manager.get_items(project.id))
    assert titles == ["分解", "状態", "認証"]

    # 新しい Task を追加すると、その分だけ追加生成される。
    _write_task(task_dir, "Task3.md", "# 永続化\n")
    delta = manager.create_items_from_tasks(parent.id, "implementation", "harness-implement")
    assert [item.title for item in delta] == ["永続化"]


def test_create_items_from_tasks_returns_empty_without_task_files(tmp_path) -> None:
    manager = StateManager(home=str(tmp_path / "home"), vault_root=str(tmp_path / "vault"))
    project = manager.create_project("Prod", project_id="proj")
    parent = manager.add_item(project.id, "分解", "breakdown", "task-planner", item_id="parent")

    assert manager.create_items_from_tasks(parent.id, "implementation", "harness-implement") == []


def test_update_item_rejects_unknown_fields(tmp_path) -> None:
    manager = StateManager(home=str(tmp_path / "home"), vault_root=str(tmp_path / "vault"))
    project = manager.create_project("Proj", project_id="proj")
    manager.add_item(project.id, "Task1", "todo", "task-planner", item_id="item1")

    with pytest.raises(StateError):
        manager.update_item("item1", {"unexpected": True})


def test_project_lock_prevents_lost_updates(tmp_path) -> None:
    manager = StateManager(home=str(tmp_path / "home"), vault_root=str(tmp_path / "vault"))
    project = manager.create_project("Proj", project_id="proj")

    def worker(index: int) -> None:
        manager.add_item(project.id, "Task %s" % index, "todo", "task-planner")

    threads = [threading.Thread(target=worker, args=(index,)) for index in range(40)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    items = manager.get_items(project.id)
    assert len(items) == 40
    assert sorted(item.title for item in items) == sorted("Task %s" % index for index in range(40))
