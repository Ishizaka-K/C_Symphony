from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from app.controller import AppController
from app.core.models import Item, ItemStatus, Project


class FakeState:
    def __init__(self) -> None:
        self.projects = {
            "project-1": Project("project-1", "Project A", "/vault/Project A", "2026-06-19T00:00:00Z")
        }
        self.items = {
            "item-1": Item("item-1", "project-1", "Task 1", "design", "harness-design"),
            "item-2": Item("item-2", "project-1", "Task 2", "implementation", "harness-implement"),
        }
        self.execution_updates = []

    def create_project(self, name: str, vault_root: str = None):
        project = Project("project-new", name, vault_root or "/vault", "2026-06-19T00:00:00Z")
        self.projects[project.id] = project
        return project

    def add_item(self, project_id: str, title: str, column: str, skill_type: str):
        item = Item("item-new", project_id, title, column, skill_type)
        self.items[item.id] = item
        return item

    def get_project(self, project_id: str):
        return self.projects[project_id]

    def get_items(self, project_id: str):
        return [item for item in self.items.values() if item.project_id == project_id]

    def get_item(self, item_id: str, project_id: str = None):
        item = self.items[item_id]
        if project_id is not None and item.project_id != project_id:
            raise KeyError(item_id)
        return item

    def update_item(self, item_id: str, changes):
        item = self.items[item_id]
        updated = Item.from_dict(item.to_dict())
        for key, value in changes.items():
            setattr(updated, key, value)
        self.items[item_id] = updated
        return updated

    def update_execution_status(self, item_id: str, status: str, exit_code=None, project_id: str = None):
        self.execution_updates.append((item_id, status, project_id))
        item_status = ItemStatus.IN_PROGRESS.value if status in ("starting", "running") else status
        return self.update_item(item_id, {"status": item_status})


class FakeRunner(QObject):
    logEmitted = Signal(str, dict)
    statusChanged = Signal(str, str)

    def __init__(self) -> None:
        super().__init__()
        self.busy_projects = set()
        self.starts = []
        self.inputs = []
        self.stops = []
        self.start_result = True

    def is_project_busy(self, project_id: str) -> bool:
        return project_id in self.busy_projects

    def start(self, item, project, skill_type: str) -> bool:
        self.starts.append((item.id, project.id, skill_type))
        return self.start_result

    def send_input(self, item_id: str, text: str) -> bool:
        self.inputs.append((item_id, text))
        return True

    def stop(self, item_id: str) -> bool:
        self.stops.append(item_id)
        return True


def make_controller():
    state = FakeState()
    runner = FakeRunner()
    controller = AppController(state, object(), runner)
    return controller, state, runner


class FakeFanoutConfig:
    """fan-out 対象 skill を持つ config スタブ。"""

    def __init__(self, target=None) -> None:
        self.target = target or {"column": "implementation", "skill_type": "harness-implement"}

    def fanout_target(self, skill_type: str):
        if skill_type == "task-planner":
            return dict(self.target)
        return None


def test_completed_breakdown_item_fans_out_into_one_item_per_task() -> None:
    state = FakeState()
    # 分解アイテムを breakdown 列に置く。
    state.items["bd"] = Item("bd", "project-1", "分解", "breakdown", "task-planner")
    # state は Task ごとに 1 アイテムを生成して返す（冪等は state 側責務）。
    children = [
        Item("c1", "project-1", "認証", "implementation", "harness-implement"),
        Item("c2", "project-1", "状態", "implementation", "harness-implement"),
    ]

    fanout_calls = []

    def fake_create_items_from_tasks(source_item_id, column, skill_type, project_id=None):
        fanout_calls.append((source_item_id, column, skill_type, project_id))
        return children

    state.create_items_from_tasks = fake_create_items_from_tasks

    runner = FakeRunner()
    controller = AppController(state, FakeFanoutConfig(), runner)
    added = []
    controller.itemAdded.connect(added.append)

    # 分解 skill 完了を Runner 経由で通知（state は更新済みの想定）。
    state.update_execution_status("bd", "completed", project_id="project-1")
    runner.statusChanged.emit("bd", "completed")

    assert fanout_calls == [("bd", "implementation", "harness-implement", "project-1")]
    assert [item.id for item in added] == ["c1", "c2"]


def test_non_fanout_skill_does_not_create_items() -> None:
    state = FakeState()
    called = []
    state.create_items_from_tasks = lambda *a, **k: called.append(a) or []
    runner = FakeRunner()
    controller = AppController(state, FakeFanoutConfig(), runner)

    # item-1 は harness-design。fan-out 対象外。
    state.update_execution_status("item-1", "completed", project_id="project-1")
    runner.statusChanged.emit("item-1", "completed")

    assert called == []


def test_move_item_updates_column_without_starting_runner() -> None:
    controller, state, runner = make_controller()
    updated_items = []
    controller.itemUpdated.connect(updated_items.append)

    controller.move_item("item-1", "breakdown")

    assert state.items["item-1"].column == "breakdown"
    assert runner.starts == []
    assert updated_items[-1].id == "item-1"
    assert updated_items[-1].column == "breakdown"


def test_start_skill_returns_false_and_emits_error_when_project_busy() -> None:
    controller, _state, runner = make_controller()
    runner.busy_projects.add("project-1")
    errors = []
    controller.errorOccurred.connect(errors.append)

    result = controller.start_skill("item-1", "harness-design")

    assert result is False
    assert runner.starts == []
    assert len(errors) == 1
    assert "already running" in errors[0]


def test_runner_signals_are_forwarded_without_double_state_write() -> None:
    controller, state, runner = make_controller()
    logs = []
    statuses = []
    updated_items = []
    controller.logEmitted.connect(lambda item_id, entry: logs.append((item_id, entry)))
    controller.statusChanged.connect(lambda item_id, status: statuses.append((item_id, status)))
    controller.itemUpdated.connect(updated_items.append)

    def runner_emits_status(item_id, execution_status):
        # 実 Runner と同様、state を更新してから signal を emit する。
        state.update_execution_status(item_id, execution_status, project_id="project-1")
        runner.statusChanged.emit(item_id, execution_status)

    runner.logEmitted.emit("item-1", {"type": "assistant", "message": {"content": "ok"}})
    runner_emits_status("item-1", "starting")
    runner_emits_status("item-1", "running")
    runner_emits_status("item-1", "completed")

    assert logs == [("item-1", {"type": "assistant", "message": {"content": "ok"}})]
    assert statuses == [
        ("item-1", ItemStatus.IN_PROGRESS.value),
        ("item-1", ItemStatus.IN_PROGRESS.value),
        ("item-1", ItemStatus.COMPLETED.value),
    ]
    assert [item.status for item in updated_items] == [
        ItemStatus.IN_PROGRESS.value,
        ItemStatus.IN_PROGRESS.value,
        ItemStatus.COMPLETED.value,
    ]
    # Controller は再書き込みしない。execution_updates は Runner 由来の各 1 回のみ（二重書き込み無し）。
    assert state.execution_updates == [
        ("item-1", "starting", "project-1"),
        ("item-1", "running", "project-1"),
        ("item-1", "completed", "project-1"),
    ]
