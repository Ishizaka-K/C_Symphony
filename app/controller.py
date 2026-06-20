from __future__ import annotations

from typing import Any, Dict, Optional

from PySide6.QtCore import QObject, Signal

from app.core.models import ExecutionStatus, ItemStatus


class AppController(QObject):
    projectCreated = Signal(object)
    itemAdded = Signal(object)
    itemUpdated = Signal(object)
    projectLoaded = Signal(object, object)
    logEmitted = Signal(str, dict)
    statusChanged = Signal(str, str)
    errorOccurred = Signal(str)

    def __init__(self, state: Any, config: Any, runner: Any, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.state = state
        self.config = config
        self.runner = runner

        self.runner.logEmitted.connect(self._on_runner_log_emitted)
        self.runner.statusChanged.connect(self._on_runner_status_changed)
        runner_error = getattr(self.runner, "errorOccurred", None)
        if runner_error is not None:
            runner_error.connect(self._on_runner_error)

    def create_project(self, name: str, vault_root: str):
        try:
            project = self.state.create_project(name, vault_root=vault_root)
        except Exception as exc:
            self._emit_error(exc)
            raise
        self.projectCreated.emit(project)
        return project

    def add_item(self, project_id: str, title: str, column: str, skill_type: str):
        try:
            item = self.state.add_item(project_id, title, column, skill_type)
        except Exception as exc:
            self._emit_error(exc)
            raise
        self.itemAdded.emit(item)
        return item

    def move_item(self, item_id: str, to_column: str) -> None:
        self.update_item(item_id, {"column": to_column})

    def update_item(self, item_id: str, changes: Dict[str, Any]) -> None:
        # item status は実行状態（SkillRunner）から自動更新する。UI からの直接変更は拒否（D24 Low-1）。
        if "status" in changes:
            self.errorOccurred.emit("item status は直接更新できません（実行状態から自動で更新されます）")
            return
        try:
            item = self.state.update_item(item_id, changes)
        except Exception as exc:
            self._emit_error(exc)
            return
        self.itemUpdated.emit(item)

    def start_skill(self, item_id: str, skill_type: str) -> bool:
        try:
            item = self.state.get_item(item_id)
            project = self.state.get_project(item.project_id)
        except Exception as exc:
            self._emit_error(exc)
            return False

        if self.runner.is_project_busy(project.id):
            self.errorOccurred.emit("project is already running: %s" % project.name)
            return False

        try:
            started = self.runner.start(item, project, skill_type)
        except Exception as exc:
            self._emit_error(exc)
            return False

        if not started:
            self.errorOccurred.emit("failed to start skill: %s" % item.title)
            return False
        return True

    def send_input(self, item_id: str, text: str) -> None:
        try:
            sent = self.runner.send_input(item_id, text)
        except Exception as exc:
            self._emit_error(exc)
            return
        if not sent:
            self.errorOccurred.emit("failed to send input: item is not running")

    def stop(self, item_id: str) -> None:
        try:
            stopped = self.runner.stop(item_id)
        except Exception as exc:
            self._emit_error(exc)
            return
        if not stopped:
            self.errorOccurred.emit("failed to stop: item is not running")

    def shutdown(self) -> None:
        """アプリ終了時に Runner を同期クリーンアップする（孤児プロセス防止）。"""
        try:
            self.runner.shutdown()
        except Exception as exc:
            self._emit_error(exc)

    def switch_project(self, project_id: str) -> None:
        try:
            project = self.state.get_project(project_id)
            items = self.state.get_items(project_id)
        except Exception as exc:
            self._emit_error(exc)
            return
        self.projectLoaded.emit(project, items)

    def read_logs(self, item_id: str, limit: Optional[int] = None):
        # UC5: 詳細表示時に保存済みログ tail を読み出す（未選択中・切替後・再起動後も参照可能）。
        try:
            return self.state.read_logs(item_id, limit=limit)
        except Exception as exc:
            self._emit_error(exc)
            return []

    def is_project_busy(self, project_id: str) -> bool:
        try:
            return bool(self.runner.is_project_busy(project_id))
        except Exception as exc:
            self._emit_error(exc)
            return False

    def _on_runner_log_emitted(self, item_id: str, entry: dict) -> None:
        self.logEmitted.emit(item_id, entry)

    def _on_runner_error(self, item_id: str, message: str) -> None:
        self.errorOccurred.emit(message)

    def _on_runner_status_changed(self, item_id: str, execution_status: str) -> None:
        # state は SkillRunner が更新済み。ここでは読み出して item status を UI へ通知するだけ
        # （二重書き込みを避ける。Runner が唯一の execution status 書き込み元）。
        try:
            item = self.state.get_item(item_id)
        except Exception as exc:
            self._emit_error(exc)
            self.statusChanged.emit(item_id, self._execution_to_item_status(execution_status))
            return

        self.itemUpdated.emit(item)
        self.statusChanged.emit(item_id, item.status)

        if execution_status == ExecutionStatus.COMPLETED.value:
            self._maybe_fan_out(item)

    def _maybe_fan_out(self, item: Any) -> None:
        # fan-out 可否は skills.json の fanout 定義（config 駆動）だけで判定する。
        # 列名はハードコードしない（task-planner 以外は fanout 未定義のため発火しない）。
        fanout_target = getattr(self.config, "fanout_target", None)
        if not callable(fanout_target):
            return

        try:
            target = fanout_target(item.skill_type)
            if not target:
                return
            children = self.state.create_items_from_tasks(
                item.id,
                target["column"],
                target["skill_type"],
                project_id=item.project_id,
            )
        except Exception as exc:
            self._emit_error(exc)
            return

        for child in children:
            self.itemAdded.emit(child)

    def _execution_to_item_status(self, execution_status: str) -> str:
        if execution_status in (ExecutionStatus.STARTING.value, ExecutionStatus.RUNNING.value):
            return ItemStatus.IN_PROGRESS.value
        if execution_status in (
            ExecutionStatus.COMPLETED.value,
            ExecutionStatus.FAILED.value,
            ExecutionStatus.CANCELLED.value,
        ):
            return execution_status
        return ItemStatus.FAILED.value

    def _emit_error(self, exc: Exception) -> None:
        self.errorOccurred.emit(str(exc))
