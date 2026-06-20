"""SkillRunner + AppController の結合テスト（実 Runner、fake QProcess）。

実装レビュー D24(Low-1) 対応: 二重 state 書き込みが無いこと、busy 解除、
起動失敗時の error 通知、終了時 shutdown の後始末を検証する。
"""
from __future__ import annotations

from typing import List

from PySide6.QtCore import QObject, QProcess, Signal

from app.controller import AppController
from app.core.models import ItemStatus
from app.core.state import StateManager
from app.runner.skill_runner import SkillRunner


class FakeProcess(QObject):
    readyReadStandardOutput = Signal()
    started = Signal()
    errorOccurred = Signal(QProcess.ProcessError)
    finished = Signal(int, QProcess.ExitStatus)

    def __init__(self, parent: QObject = None) -> None:
        super().__init__(parent)
        self.arguments: List[str] = []
        self.program = ""
        self._state = QProcess.NotRunning
        self._lines: List[bytes] = []
        self.start_should_fail = False

    def setProgram(self, program: str) -> None:
        self.program = program

    def setArguments(self, arguments) -> None:
        self.arguments = list(arguments)

    def setProcessChannelMode(self, mode) -> None:
        self.channel_mode = mode

    def start(self) -> None:
        if self.start_should_fail:
            self._state = QProcess.NotRunning
            self.errorOccurred.emit(QProcess.FailedToStart)
            return
        self._state = QProcess.Running
        self.started.emit()

    def state(self):
        return self._state

    def write(self, payload: bytes) -> None:
        pass

    def closeWriteChannel(self) -> None:
        pass

    def terminate(self) -> None:
        self._state = QProcess.NotRunning

    def kill(self) -> None:
        self._state = QProcess.NotRunning

    def waitForFinished(self, msec: int = -1) -> bool:
        # shutdown 経路: terminate 済みなので即終了扱い + finished を配送
        self._state = QProcess.NotRunning
        self.finished.emit(143, QProcess.NormalExit)
        return True

    def canReadLine(self) -> bool:
        return bool(self._lines)

    def readLine(self) -> bytes:
        return self._lines.pop(0)

    def finish(self, exit_code: int) -> None:
        self._state = QProcess.NotRunning
        self.finished.emit(exit_code, QProcess.NormalExit)


class FakeConfig:
    def base_flags(self):
        return ["--input-format", "stream-json", "--output-format", "stream-json", "--verbose"]

    def resolve_slash(self, skill_type: str) -> str:
        return "/harness-design"


def _make(tmp_path):
    state = StateManager(home=str(tmp_path / "home"), vault_root=str(tmp_path / "vault"))
    project = state.create_project("Proj", project_id="proj_1")
    item = state.add_item(project.id, "設計", "design", "harness-design", item_id="item_1")
    created: List[FakeProcess] = []

    def factory(parent):
        proc = FakeProcess(parent)
        created.append(proc)
        return proc

    runner = SkillRunner(state, FakeConfig(), process_factory=factory, timer_factory=lambda ms, cb: None)
    controller = AppController(state, FakeConfig(), runner)
    return state, project, item, runner, controller, created


def test_no_double_write_and_busy_release(tmp_path):
    state, project, item, runner, controller, created = _make(tmp_path)
    item_statuses = []
    controller.statusChanged.connect(lambda iid, s: item_statuses.append(s))

    assert controller.start_skill(item.id, "harness-design") is True
    created[0].finish(0)

    # 完了後: busy 解除、item は completed、execution は 1 本だけ
    assert runner.is_project_busy(project.id) is False
    assert state.get_item(item.id).status == ItemStatus.COMPLETED.value
    assert len(state.load(project.id)["executions"]) == 1
    assert item_statuses[-1] == ItemStatus.COMPLETED.value


def test_start_failure_emits_error_and_failed(tmp_path):
    state, project, item, runner, controller, created = _make(tmp_path)
    errors = []
    controller.errorOccurred.connect(errors.append)

    # 次に作られる QProcess を起動失敗させる
    def failing_factory(parent):
        proc = FakeProcess(parent)
        proc.start_should_fail = True
        created.append(proc)
        return proc

    runner._process_factory = failing_factory
    controller.start_skill(item.id, "harness-design")

    assert state.get_item(item.id).status == ItemStatus.FAILED.value
    assert any("起動に失敗" in m for m in errors)
    assert runner.is_project_busy(project.id) is False


def test_shutdown_cleans_up_running_process(tmp_path):
    state, project, item, runner, controller, created = _make(tmp_path)
    assert controller.start_skill(item.id, "harness-design") is True
    assert runner.is_project_busy(project.id) is True

    controller.shutdown()

    assert runner.is_project_busy(project.id) is False
    assert item.id not in runner._procs
    assert state.get_item(item.id).status in (
        ItemStatus.CANCELLED.value,
        ItemStatus.COMPLETED.value,
        ItemStatus.FAILED.value,
    )
