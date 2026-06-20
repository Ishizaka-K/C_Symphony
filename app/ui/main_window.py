from __future__ import annotations

from typing import Dict, Iterable, Optional

from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QComboBox,
    QLabel,
    QMainWindow,
    QMessageBox,
    QSizePolicy,
    QSplitter,
    QToolBar,
    QWidget,
)
from PySide6.QtCore import Qt

from app.core.models import Item, Project
from app.ui.detail_panel import DetailPanel
from app.ui.dialogs import NewProjectDialog
from app.ui.kanban_board import KanbanBoard


class MainWindow(QMainWindow):
    """Application shell for the controller-driven PySide6 UI."""

    def __init__(self, controller, parent=None) -> None:
        super().__init__(parent)
        self.controller = controller
        self.current_project: Optional[Project] = None
        self._items: Dict[str, Item] = {}

        self.setWindowTitle("Claude Symphony")
        self.resize(1120, 760)

        self.project_combo = QComboBox()
        self.project_combo.setObjectName("projectCombo")
        self.project_combo.currentIndexChanged.connect(self._on_project_selected)

        self.new_project_action = QAction("+ New", self)
        self.new_project_action.triggered.connect(self._on_new_project)

        wordmark = QLabel("Claude Symphony")
        wordmark.setObjectName("wordmark")
        project_label = QLabel("Project")
        project_label.setObjectName("toolbarLabel")
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

        toolbar = QToolBar("Main")
        toolbar.setMovable(False)
        toolbar.addWidget(wordmark)
        toolbar.addWidget(spacer)
        toolbar.addWidget(project_label)
        toolbar.addWidget(self.project_combo)
        toolbar.addAction(self.new_project_action)
        self.addToolBar(toolbar)

        self.board = KanbanBoard(controller)
        self.detail_panel = DetailPanel(controller)
        self.board.itemSelected.connect(self.show_detail)

        splitter = QSplitter(Qt.Vertical)
        splitter.addWidget(self.board)
        splitter.addWidget(self.detail_panel)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        self.setCentralWidget(splitter)

        self._connect_controller_signals()

    def _connect_controller_signals(self) -> None:
        self._connect_if_present("projectCreated", self._on_project_created)
        self._connect_if_present("itemAdded", self._on_item_added)
        self._connect_if_present("itemUpdated", self._on_item_updated)
        self._connect_if_present("projectLoaded", self._on_project_loaded)
        self._connect_if_present("logEmitted", self._on_log_emitted)
        self._connect_if_present("statusChanged", self._on_status_changed)
        self._connect_if_present("errorOccurred", self._on_error)

    def _connect_if_present(self, signal_name: str, slot) -> None:
        signal = getattr(self.controller, signal_name, None)
        if signal is not None:
            signal.connect(slot)

    def add_project_option(self, project: Project) -> None:
        for index in range(self.project_combo.count()):
            if self.project_combo.itemData(index) == project.id:
                self.project_combo.setItemText(index, project.name)
                return
        self.project_combo.addItem(project.name, project.id)

    def render_items(self, items: Iterable[Item]) -> None:
        item_list = list(items)
        self._items = {item.id: item for item in item_list}
        project_id = self.current_project.id if self.current_project is not None else None
        self.board.render(item_list, project_id=project_id)

    def show_detail(self, item_id: str) -> None:
        item = self._items.get(item_id)
        if item is not None:
            self.detail_panel.show_item(item)

    def _on_new_project(self) -> None:
        values = NewProjectDialog.get_values(self)
        if values is None:
            return
        name, vault_root = values
        self.controller.create_project(name, vault_root)

    def _on_project_selected(self, index: int) -> None:
        if index < 0:
            return
        project_id = self.project_combo.itemData(index)
        if project_id:
            self.controller.switch_project(project_id)

    def _on_project_created(self, project: Project) -> None:
        self.add_project_option(project)
        self.project_combo.setCurrentIndex(self.project_combo.findData(project.id))

    def _on_project_loaded(self, project: Project, items) -> None:
        self.current_project = project
        self.add_project_option(project)
        index = self.project_combo.findData(project.id)
        if index >= 0 and self.project_combo.currentIndex() != index:
            was_blocked = self.project_combo.blockSignals(True)
            self.project_combo.setCurrentIndex(index)
            self.project_combo.blockSignals(was_blocked)
        self.render_items(items)

    def _on_item_added(self, item: Item) -> None:
        # 実行中に別プロジェクトへ切替済みの場合、その完了由来の子を現ボードへ混入させない。
        if self.current_project is None or item.project_id != self.current_project.id:
            return
        self._items[item.id] = item
        self.board.update_card(item)

    def _on_item_updated(self, item: Item) -> None:
        if self.current_project is None or item.project_id != self.current_project.id:
            return
        self._items[item.id] = item
        self.board.update_card(item)
        self.detail_panel.update_item(item)

    def _on_log_emitted(self, item_id: str, entry: dict) -> None:
        if self.detail_panel.item is not None and self.detail_panel.item.id == item_id:
            self.detail_panel.append_log(entry)

    def _on_status_changed(self, item_id: str, item_status: str) -> None:
        self.detail_panel.set_status(item_id, item_status)

    def _on_error(self, message: str) -> None:
        QMessageBox.critical(self, "エラー", message)
