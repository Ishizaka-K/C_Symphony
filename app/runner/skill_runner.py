from __future__ import annotations

import os
from typing import Any, Callable, Dict, Optional

from PySide6.QtCore import QObject, QProcess, QTimer, Signal

from app.core.skill_protocol import build_args, decide_status, parse_stream_json, user_message_line


ProcessFactory = Callable[[QObject], QProcess]
TimerFactory = Callable[[int, Callable[[], None]], None]


class SkillRunner(QObject):
    logEmitted = Signal(str, dict)
    statusChanged = Signal(str, str)
    errorOccurred = Signal(str, str)  # (item_id, message)

    def __init__(
        self,
        state: Any,
        config: Any,
        process_factory: Optional[ProcessFactory] = None,
        timer_factory: Optional[TimerFactory] = None,
        program: str = "claude",
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self.state = state
        self.config = config
        self.program = program
        self._process_factory = process_factory or self._default_process_factory
        self._timer_factory = timer_factory or QTimer.singleShot
        self._procs: Dict[str, QProcess] = {}
        self._running_by_project: Dict[str, str] = {}
        self._project_by_item: Dict[str, str] = {}
        self._force_stopped = set()

    def is_project_busy(self, project_id: str) -> bool:
        return project_id in self._running_by_project

    def start(self, item: Any, project: Any, skill_type: str) -> bool:
        if self.is_project_busy(project.id):
            return False
        if item.id in self._procs:
            return False

        slash = self.config.resolve_slash(skill_type)
        slash = self._append_task_arg(slash, item, project)
        args = build_args(project.vault_path, self.config.base_flags())
        self.state.create_execution(item.id, skill_type=skill_type, project_id=project.id)
        self.statusChanged.emit(item.id, "starting")

        proc = self._process_factory(self)
        proc.setProgram(self.program)
        proc.setArguments(args)
        proc.setProcessChannelMode(QProcess.MergedChannels)
        proc.readyReadStandardOutput.connect(lambda item_id=item.id: self._on_ready_read(item_id))
        proc.started.connect(lambda item_id=item.id, initial=slash: self._on_started(item_id, initial))
        proc.errorOccurred.connect(lambda error, item_id=item.id: self._on_error(item_id, error))
        proc.finished.connect(lambda exit_code, _exit_status, item_id=item.id: self._on_finished(item_id, exit_code))

        self._procs[item.id] = proc
        self._running_by_project[project.id] = item.id
        self._project_by_item[item.id] = project.id
        proc.start()
        return True

    def send_input(self, item_id: str, text: str) -> bool:
        proc = self._procs.get(item_id)
        if proc is None or proc.state() != QProcess.Running:
            return False

        entry = self.state.append_log(item_id, {"type": "user_input", "content": text}, self._project_by_item.get(item_id))
        self.logEmitted.emit(item_id, entry)
        proc.write(user_message_line(text))
        return True

    def stop(self, item_id: str) -> bool:
        proc = self._procs.get(item_id)
        if proc is None:
            return False

        proc.closeWriteChannel()
        self._timer_factory(5000, lambda item_id=item_id: self._terminate_if_running(item_id))
        return True

    def _append_task_arg(self, slash: str, item: Any, project: Any) -> str:
        """fan-out 由来の子アイテムには、対象 Task の相対パスを slash 引数として渡す。

        これにより Task1/Task2 のカードが、それぞれ実体の Task ファイルを指して
        実装される（カードと Task の 1 対 1 対応を実行時に保証する）。
        Vault 外を指す task_path は安全のため無視する。
        """
        task_path = (getattr(item, "metadata", None) or {}).get("task_path")
        if not task_path:
            return slash
        vault_real = os.path.realpath(project.vault_path)
        task_real = os.path.realpath(task_path)
        if os.path.commonpath([vault_real, task_real]) != vault_real:
            return slash
        relative_task = os.path.relpath(task_real, vault_real)
        return "%s %s" % (slash, relative_task)

    def _default_process_factory(self, parent: QObject) -> QProcess:
        return QProcess(parent)

    def _on_started(self, item_id: str, slash: str) -> None:
        proc = self._procs.get(item_id)
        if proc is None:
            return

        project_id = self._project_by_item.get(item_id)
        self.state.update_execution_status(item_id, "running", project_id=project_id)
        self.statusChanged.emit(item_id, "running")
        proc.write(user_message_line(slash))

    def _on_ready_read(self, item_id: str) -> None:
        proc = self._procs.get(item_id)
        if proc is None:
            return

        while proc.canReadLine():
            line = bytes(proc.readLine()).decode("utf-8", "replace")
            entry = parse_stream_json(line)
            stored = self.state.append_log(item_id, entry, self._project_by_item.get(item_id))
            self.logEmitted.emit(item_id, stored)

    def _terminate_if_running(self, item_id: str) -> None:
        proc = self._procs.get(item_id)
        if proc is None or proc.state() != QProcess.Running:
            return

        self._force_stopped.add(item_id)
        proc.terminate()
        self._timer_factory(2000, lambda item_id=item_id: self._kill_if_running(item_id))

    def _kill_if_running(self, item_id: str) -> None:
        proc = self._procs.get(item_id)
        if proc is not None and proc.state() == QProcess.Running:
            proc.kill()

    def _on_error(self, item_id: str, error: QProcess.ProcessError) -> None:
        proc = self._procs.get(item_id)
        if proc is not None and proc.state() == QProcess.NotRunning:
            self.errorOccurred.emit(
                item_id, "SKILL の起動に失敗しました（%s: %s）" % (self.program, error)
            )
            self._finalize(item_id, "failed", exit_code=1)

    def shutdown(self) -> None:
        """アプリ終了時の同期クリーンアップ（孤児プロセス防止）。

        通常の stop は非ブロッキングだが、終了時はイベントループが止まるため
        ここでは waitForFinished で同期的に終了させ、残存を cancelled で確定する。
        """
        for item_id in list(self._procs.keys()):
            proc = self._procs.get(item_id)
            if proc is None:
                continue
            if proc.state() != QProcess.NotRunning:
                self._force_stopped.add(item_id)
                proc.closeWriteChannel()
                proc.terminate()
                if not proc.waitForFinished(1500):
                    proc.kill()
                    proc.waitForFinished(500)
        # finished が配送されず残ったものは cancelled で確定し index を掃除
        for item_id in list(self._procs.keys()):
            self._finalize(item_id, "cancelled", exit_code=None)

    def _on_finished(self, item_id: str, exit_code: int) -> None:
        if item_id not in self._procs:
            return
        status = decide_status(item_id in self._force_stopped, exit_code)
        self._finalize(item_id, status, exit_code=exit_code)

    def _finalize(self, item_id: str, status: str, exit_code: Optional[int] = None) -> None:
        if item_id not in self._procs:
            return

        project_id = self._project_by_item.get(item_id)
        self.state.update_execution_status(item_id, status, exit_code=exit_code, project_id=project_id)
        self.statusChanged.emit(item_id, status)
        self._procs.pop(item_id, None)
        self._force_stopped.discard(item_id)
        self._project_by_item.pop(item_id, None)
        for current_project_id, current_item_id in list(self._running_by_project.items()):
            if current_item_id == item_id:
                self._running_by_project.pop(current_project_id, None)
