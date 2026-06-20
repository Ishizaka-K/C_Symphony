from __future__ import annotations

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QPushButton

from app.core.models import Item, ItemStatus, Project
from app.ui.card_widget import CardWidget
from app.ui.detail_panel import DetailPanel
from app.ui.dialogs import AddItemDialog, NewProjectDialog
from app.ui.kanban_board import KanbanBoard
from app.ui.main_window import MainWindow


class DummyController(QObject):
    projectCreated = Signal(object)
    itemAdded = Signal(object)
    itemUpdated = Signal(object)
    projectLoaded = Signal(object, object)
    logEmitted = Signal(str, object)
    statusChanged = Signal(str, str)
    errorOccurred = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.created_projects = []
        self.added_items = []
        self.moved_items = []
        self.started = []
        self.inputs = []
        self.stopped = []
        self.switched = []
        self.updated = []
        self.busy_projects = set()
        self.start_result = True

    def create_project(self, name: str, vault_root: str):
        self.created_projects.append((name, vault_root))
        project = Project("project-1", name, vault_root, "2026-06-19T00:00:00")
        self.projectCreated.emit(project)
        return project

    def add_item(self, project_id, title, column, skill_type):
        self.added_items.append((project_id, title, column, skill_type))
        item = Item("item-new", project_id, title, column, skill_type)
        self.itemAdded.emit(item)
        return item

    def move_item(self, item_id, to_column) -> None:
        self.moved_items.append((item_id, to_column))

    def start_skill(self, item_id, skill_type) -> bool:
        self.started.append((item_id, skill_type))
        if not self.start_result:
            self.errorOccurred.emit("busy")
        return self.start_result

    def send_input(self, item_id, text) -> None:
        self.inputs.append((item_id, text))

    def stop(self, item_id) -> None:
        self.stopped.append(item_id)

    def switch_project(self, project_id) -> None:
        self.switched.append(project_id)

    def update_item(self, item_id, changes) -> None:
        self.updated.append((item_id, changes))

    def is_project_busy(self, project_id) -> bool:
        return project_id in self.busy_projects


def make_item(
    item_id: str = "item-1",
    column: str = "design",
    status: str = ItemStatus.PENDING.value,
    skill_type: str = "harness-design",
) -> Item:
    return Item(
        id=item_id,
        project_id="project-1",
        title="設計書作成",
        column=column,
        skill_type=skill_type,
        status=status,
    )


def test_card_widget_start_button_calls_controller(qtbot) -> None:
    controller = DummyController()
    widget = CardWidget(make_item(), controller)
    qtbot.addWidget(widget)

    qtbot.mouseClick(widget.start_button, Qt.LeftButton)

    assert controller.started == [("item-1", "harness-design")]


def test_card_widget_disables_start_when_project_busy(qtbot) -> None:
    controller = DummyController()
    controller.busy_projects.add("project-1")
    widget = CardWidget(make_item(), controller)
    qtbot.addWidget(widget)

    assert not widget.start_button.isEnabled()


def test_detail_panel_enables_input_and_stop_only_in_progress(qtbot) -> None:
    controller = DummyController()
    panel = DetailPanel(controller)
    qtbot.addWidget(panel)

    panel.show_item(make_item(status=ItemStatus.PENDING.value))
    assert not panel.input_edit.isEnabled()
    assert not panel.send_button.isEnabled()
    assert not panel.stop_button.isEnabled()

    panel.show_item(make_item(status=ItemStatus.IN_PROGRESS.value))
    assert panel.input_edit.isEnabled()
    assert panel.send_button.isEnabled()
    assert panel.stop_button.isEnabled()


def test_detail_panel_send_and_stop_call_controller(qtbot) -> None:
    controller = DummyController()
    panel = DetailPanel(controller)
    qtbot.addWidget(panel)
    panel.show_item(make_item(status=ItemStatus.IN_PROGRESS.value))

    panel.input_edit.setText("続けてください")
    qtbot.mouseClick(panel.send_button, Qt.LeftButton)
    qtbot.mouseClick(panel.stop_button, Qt.LeftButton)

    assert controller.inputs == [("item-1", "続けてください")]
    assert controller.stopped == ["item-1"]
    assert panel.input_edit.text() == ""


def test_detail_panel_append_log_scrolls_to_bottom(qtbot) -> None:
    controller = DummyController()
    panel = DetailPanel(controller)
    qtbot.addWidget(panel)

    for index in range(40):
        panel.append_log({"message": f"log {index}"})

    scrollbar = panel.log_view.verticalScrollBar()
    assert scrollbar.value() == scrollbar.maximum()


def test_kanban_drop_cancel_moves_without_start(qtbot) -> None:
    controller = DummyController()
    board = KanbanBoard(controller)
    qtbot.addWidget(board)
    board.render([make_item()])

    board.handle_drop("item-1", "breakdown", ask_start=False)

    assert controller.moved_items == [("item-1", "breakdown")]
    assert controller.started == []


def test_kanban_drop_execute_moves_then_starts(qtbot) -> None:
    controller = DummyController()
    board = KanbanBoard(controller)
    qtbot.addWidget(board)
    board.render([make_item()])

    board.handle_drop("item-1", "implementation", ask_start=True)

    assert controller.moved_items == [("item-1", "implementation")]
    assert controller.started == [("item-1", "harness-design")]


def test_kanban_add_button_calls_controller(qtbot, monkeypatch) -> None:
    controller = DummyController()
    board = KanbanBoard(controller)
    qtbot.addWidget(board)
    board.current_project_id = "project-1"
    monkeypatch.setattr(
        AddItemDialog,
        "get_values",
        staticmethod(lambda column, parent=None: ("Task1", "harness-implement")),
    )

    add_button = board._add_buttons["implementation"]
    assert add_button is not None
    qtbot.mouseClick(add_button, Qt.LeftButton)

    assert controller.added_items == [("project-1", "Task1", "implementation", "harness-implement")]


def test_main_window_new_project_calls_controller(qtbot, monkeypatch) -> None:
    controller = DummyController()
    window = MainWindow(controller)
    qtbot.addWidget(window)
    monkeypatch.setattr(
        NewProjectDialog,
        "get_values",
        staticmethod(lambda parent=None: ("Sample", "/vault")),
    )

    window.new_project_action.trigger()

    assert controller.created_projects == [("Sample", "/vault")]


def test_main_window_routes_controller_signals(qtbot) -> None:
    controller = DummyController()
    window = MainWindow(controller)
    qtbot.addWidget(window)
    project = Project("project-1", "Sample", "/vault", "2026-06-19T00:00:00")
    item = make_item(status=ItemStatus.IN_PROGRESS.value)

    controller.projectLoaded.emit(project, [item])
    window.show_detail("item-1")
    controller.logEmitted.emit("item-1", {"message": "started"})
    controller.statusChanged.emit("item-1", ItemStatus.COMPLETED.value)

    assert "started" in window.detail_panel.log_view.toPlainText()
    assert not window.detail_panel.input_edit.isEnabled()
