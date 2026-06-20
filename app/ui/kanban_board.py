from __future__ import annotations

from typing import Dict, Iterable, List, Optional

from PySide6.QtCore import QByteArray, QMimeData, Qt, Signal
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.core.models import Item
from app.ui.card_widget import CardWidget
from app.ui.dialogs import AddItemDialog
from app.ui.theme import MOVEMENT_NUMERALS


ITEM_ID_MIME = "application/x-claude-symphony-item-id"

# 設計→分解→実装は順序＝楽章。番号 I/II/III が情報になる。
COLUMNS = [
    ("design", "設計 & レビュー"),
    ("breakdown", "タスク分解 & レビュー"),
    ("implementation", "実装 & レビュー"),
]


class ColumnListWidget(QListWidget):
    itemDropped = Signal(str, str)

    def __init__(self, column: str, parent=None) -> None:
        super().__init__(parent)
        self.column = column
        self.setObjectName(f"columnList_{column}")
        self.setAcceptDrops(True)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setSpacing(8)
        self.setFrameShape(QFrame.NoFrame)

    def startDrag(self, supported_actions) -> None:  # noqa: N802 - Qt override
        current = self.currentItem()
        if current is None:
            return
        item_id = current.data(Qt.UserRole)
        if not item_id:
            return

        mime = QMimeData()
        mime.setData(ITEM_ID_MIME, QByteArray(str(item_id).encode("utf-8")))
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.MoveAction)

    def dragEnterEvent(self, event) -> None:  # noqa: N802 - Qt override
        if event.mimeData().hasFormat(ITEM_ID_MIME):
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event) -> None:  # noqa: N802 - Qt override
        if event.mimeData().hasFormat(ITEM_ID_MIME):
            event.acceptProposedAction()
            return
        super().dragMoveEvent(event)

    def dropEvent(self, event) -> None:  # noqa: N802 - Qt override
        if not event.mimeData().hasFormat(ITEM_ID_MIME):
            super().dropEvent(event)
            return
        item_id = bytes(event.mimeData().data(ITEM_ID_MIME)).decode("utf-8")
        self.itemDropped.emit(item_id, self.column)
        event.acceptProposedAction()


class KanbanBoard(QWidget):
    """Three-column board. Mutations are delegated to controller methods."""

    itemSelected = Signal(str)

    def __init__(self, controller, parent=None) -> None:
        super().__init__(parent)
        self.controller = controller
        self.current_project_id: Optional[str] = None
        self._items_by_id: Dict[str, Item] = {}
        self._lists: Dict[str, ColumnListWidget] = {}
        self._counts: Dict[str, QLabel] = {}
        self._add_buttons: Dict[str, QPushButton] = {}

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(14)

        for column, title in COLUMNS:
            frame = QFrame()
            frame.setObjectName("columnFrame")
            column_layout = QVBoxLayout(frame)
            column_layout.setContentsMargins(14, 14, 14, 14)
            column_layout.setSpacing(10)

            marker = QLabel(MOVEMENT_NUMERALS.get(column, ""))
            marker.setObjectName("movementMarker")
            title_label = QLabel(title)
            title_label.setObjectName("columnTitle")
            count_label = QLabel("0")
            count_label.setObjectName("columnCount")
            self._counts[column] = count_label

            add_button = QPushButton("+")
            add_button.setObjectName("addButton")
            add_button.setFixedWidth(34)
            add_button.setToolTip("アイテムを追加")
            add_button.clicked.connect(lambda _checked=False, col=column: self._on_add_item(col))
            self._add_buttons[column] = add_button

            header = QHBoxLayout()
            header.setSpacing(8)
            header.addWidget(marker)
            header.addWidget(title_label)
            header.addStretch(1)
            header.addWidget(count_label)
            header.addWidget(add_button)
            column_layout.addLayout(header)

            rule = QFrame()
            rule.setObjectName("columnHeaderRule")
            rule.setFrameShape(QFrame.HLine)
            column_layout.addWidget(rule)

            list_widget = ColumnListWidget(column)
            list_widget.itemDropped.connect(self.handle_drop)
            self._lists[column] = list_widget
            column_layout.addWidget(list_widget, 1)
            layout.addWidget(frame, 1)

    def render(self, items: Iterable[Item], project_id: Optional[str] = None) -> None:
        if project_id is not None:
            self.current_project_id = project_id
        self._items_by_id = {item.id: item for item in items}

        for list_widget in self._lists.values():
            list_widget.clear()

        counts: Dict[str, int] = {column: 0 for column in self._lists}
        for item in self._items_by_id.values():
            list_widget = self._lists.get(item.column)
            if list_widget is None:
                continue
            counts[item.column] += 1
            list_item = QListWidgetItem()
            list_item.setData(Qt.UserRole, item.id)

            card = CardWidget(item, self.controller)
            card.selected.connect(self.itemSelected)
            list_item.setSizeHint(card.sizeHint())
            list_widget.addItem(list_item)
            list_widget.setItemWidget(list_item, card)

        for column, count_label in self._counts.items():
            count_label.setText(str(counts.get(column, 0)))

    def update_card(self, item: Item) -> None:
        items: List[Item] = list(self._items_by_id.values())
        replaced = False
        for index, existing in enumerate(items):
            if existing.id == item.id:
                items[index] = item
                replaced = True
                break
        if not replaced:
            items.append(item)
        self.render(items)

    def handle_drop(self, item_id: str, to_column: str, ask_start: Optional[bool] = None) -> None:
        item = self._items_by_id.get(item_id)
        skill_type = item.skill_type if item is not None else ""
        self.controller.move_item(item_id, to_column)

        if ask_start is None:
            ask_start = self._confirm_start()
        if ask_start and skill_type:
            result = self.controller.start_skill(item_id, skill_type)
            if result is False:
                return

    def _confirm_start(self) -> bool:
        box = QMessageBox(self)
        box.setWindowTitle("Skill 起動")
        box.setText("移動先の列で Skill を実行しますか？")
        run_button = box.addButton("実行", QMessageBox.AcceptRole)
        cancel_button = box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(cancel_button)
        box.exec()
        return box.clickedButton() == run_button

    def _on_add_item(self, column: str) -> None:
        if not self.current_project_id:
            QMessageBox.warning(self, "プロジェクト未選択", "先にプロジェクトを選択してください。")
            return
        values = AddItemDialog.get_values(column, self)
        if values is None:
            return
        title, skill_type = values
        self.controller.add_item(self.current_project_id, title, column, skill_type)
