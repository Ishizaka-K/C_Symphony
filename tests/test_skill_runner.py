from __future__ import annotations

import json
from typing import Callable, List

import pytest
from PySide6.QtCore import QObject, QProcess, Signal

from app.core.state import StateManager
from app.runner.skill_runner import SkillRunner


class FakeProcess(QObject):
    readyReadStandardOutput = Signal()
    started = Signal()
    errorOccurred = Signal(QProcess.ProcessError)
    finished = Signal(int, QProcess.ExitStatus)

    def __init__(self, parent: QObject = None) -> None:
        super().__init__(parent)
        self.program = ""
        self.arguments = []
        self.channel_mode = None
        self.writes: List[bytes] = []
        self.closed = False
        self.terminated = False
        self.killed = False
        self._state = QProcess.NotRunning
        self._lines: List[bytes] = []

    def setProgram(self, program: str) -> None:
        self.program = program

    def setArguments(self, arguments) -> None:
        self.arguments = list(arguments)

    def setProcessChannelMode(self, mode) -> None:
        self.channel_mode = mode

    def start(self) -> None:
        self._state = QProcess.Running
        self.started.emit()

    def state(self):
        return self._state

    def write(self, payload: bytes) -> None:
        self.writes.append(bytes(payload))

    def closeWriteChannel(self) -> None:
        self.closed = True

    def terminate(self) -> None:
        self.terminated = True

    def kill(self) -> None:
        self.killed = True

    def canReadLine(self) -> bool:
        return bool(self._lines)

    def readLine(self) -> bytes:
        return self._lines.pop(0)

    def push_stdout(self, line: str) -> None:
        self._lines.append(line.encode("utf-8"))
        self.readyReadStandardOutput.emit()

    def finish(self, exit_code: int) -> None:
        self._state = QProcess.NotRunning
        self.finished.emit(exit_code, QProcess.NormalExit)


class FakeConfig:
    def base_flags(self):
        return ["--input-format", "stream-json", "--output-format", "stream-json", "--verbose"]

    def resolve_slash(self, skill_type: str) -> str:
        assert skill_type == "impl"
        return "/harness-implement"


@pytest.fixture
def project_and_item(tmp_path):
    state = StateManager(home=str(tmp_path / "home"), vault_root=str(tmp_path / "vaults"))
    project = state.create_project("ProjectA", project_id="proj_1")
    item = state.add_item(project.id, "Task2", "impl", "impl", item_id="item_1")
    return state, project, item


def _decode_user_message(payload: bytes) -> str:
    data = json.loads(payload.decode("utf-8"))
    return data["message"]["content"]


def test_start_writes_initial_slash_and_streams_logs(qtbot, project_and_item):
    state, project, item = project_and_item
    created: List[FakeProcess] = []

    def factory(parent):
        proc = FakeProcess(parent)
        created.append(proc)
        return proc

    runner = SkillRunner(state, FakeConfig(), process_factory=factory)
    statuses = []
    logs = []
    runner.statusChanged.connect(lambda item_id, status: statuses.append((item_id, status)))
    runner.logEmitted.connect(lambda item_id, entry: logs.append((item_id, entry)))

    assert runner.start(item, project, "impl") is True
    proc = created[0]

    assert proc.program == "claude"
    assert proc.arguments == [
        "-p",
        "--input-format",
        "stream-json",
        "--output-format",
        "stream-json",
        "--verbose",
        "--add-dir",
        project.vault_path,
    ]
    assert "/harness-implement" not in proc.arguments
    assert statuses[:2] == [(item.id, "starting"), (item.id, "running")]
    assert _decode_user_message(proc.writes[0]) == "/harness-implement"
    assert runner.is_project_busy(project.id) is True
    second = state.add_item(project.id, "Blocked while busy", "impl", "impl", item_id="item_2")
    assert runner.start(second, project, "impl") is False

    proc.push_stdout('{"type":"assistant","message":{"content":"ok"}}\n')

    assert logs[0][0] == item.id
    assert logs[0][1]["type"] == "assistant"
    stored = state.load(project.id)
    assert stored["executions"][-1]["status"] == "running"


def test_fanout_child_passes_relative_task_path_as_slash_arg(qtbot, tmp_path):
    state = StateManager(home=str(tmp_path / "home"), vault_root=str(tmp_path / "vaults"))
    project = state.create_project("ProjectA", project_id="proj_1")
    task_path = "%s/Task/Task1.md" % project.vault_path
    child = state.add_item(
        project.id,
        "認証",
        "implementation",
        "impl",
        metadata={"task_path": task_path},
        item_id="child_1",
    )

    created: List[FakeProcess] = []
    runner = SkillRunner(
        state,
        FakeConfig(),
        process_factory=lambda parent: created.append(FakeProcess(parent)) or created[-1],
    )

    assert runner.start(child, project, "impl") is True
    # slash 引数に Vault 相対の Task パスが付与される（カードと Task の 1:1 対応）。
    assert _decode_user_message(created[0].writes[0]) == "/harness-implement Task/Task1.md"


def test_fanout_child_ignores_task_path_outside_vault(qtbot, tmp_path):
    state = StateManager(home=str(tmp_path / "home"), vault_root=str(tmp_path / "vaults"))
    project = state.create_project("ProjectA", project_id="proj_1")
    child = state.add_item(
        project.id,
        "外部",
        "implementation",
        "impl",
        metadata={"task_path": "/etc/passwd"},
        item_id="child_2",
    )

    created: List[FakeProcess] = []
    runner = SkillRunner(
        state,
        FakeConfig(),
        process_factory=lambda parent: created.append(FakeProcess(parent)) or created[-1],
    )

    assert runner.start(child, project, "impl") is True
    # Vault 外のパスは無視し、素の slash のまま。
    assert _decode_user_message(created[0].writes[0]) == "/harness-implement"


def test_send_input_only_writes_when_running(project_and_item):
    state, project, item = project_and_item
    created: List[FakeProcess] = []
    runner = SkillRunner(state, FakeConfig(), process_factory=lambda parent: created.append(FakeProcess(parent)) or created[-1])

    assert runner.send_input(item.id, "before start") is False
    assert runner.start(item, project, "impl") is True
    proc = created[0]

    assert runner.send_input(item.id, "continue") is True
    assert _decode_user_message(proc.writes[-1]) == "continue"

    proc.finish(0)
    assert runner.send_input(item.id, "after finish") is False


def test_stop_is_staged_and_force_stop_becomes_cancelled(project_and_item):
    state, project, item = project_and_item
    created: List[FakeProcess] = []
    timers = []

    def factory(parent):
        proc = FakeProcess(parent)
        created.append(proc)
        return proc

    def timer(delay_ms: int, callback: Callable[[], None]) -> None:
        timers.append((delay_ms, callback))

    runner = SkillRunner(state, FakeConfig(), process_factory=factory, timer_factory=timer)
    statuses = []
    runner.statusChanged.connect(lambda item_id, status: statuses.append((item_id, status)))

    assert runner.start(item, project, "impl") is True
    proc = created[0]

    assert runner.stop(item.id) is True
    assert proc.closed is True
    assert timers[0][0] == 5000
    timers[0][1]()
    assert proc.terminated is True
    assert timers[1][0] == 2000
    timers[1][1]()
    assert proc.killed is True

    proc.finish(9)

    assert statuses[-1] == (item.id, "cancelled")
    assert runner.is_project_busy(project.id) is False
    assert item.id not in runner._procs
    assert state.load(project.id)["executions"][-1]["status"] == "cancelled"


def test_normal_exit_completed_and_nonzero_exit_failed(project_and_item):
    state, project, item = project_and_item
    created: List[FakeProcess] = []
    runner = SkillRunner(state, FakeConfig(), process_factory=lambda parent: created.append(FakeProcess(parent)) or created[-1])

    assert runner.start(item, project, "impl") is True
    created[0].finish(0)
    assert state.load(project.id)["executions"][-1]["status"] == "completed"
    assert runner.is_project_busy(project.id) is False

    second = state.add_item(project.id, "Task2 again", "impl", "impl", item_id="item_2")
    assert runner.start(second, project, "impl") is True
    created[1].finish(2)
    assert state.load(project.id)["executions"][-1]["status"] == "failed"
