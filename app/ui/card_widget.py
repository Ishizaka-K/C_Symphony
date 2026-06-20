from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import QByteArray, QMimeData, QPoint, Qt, Signal
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)

from app.core.models import Item, ItemStatus


STATUS_LABELS = {
    ItemStatus.PENDING.value: "待機",
    ItemStatus.IN_PROGRESS.value: "演奏中",
    ItemStatus.COMPLETED.value: "完了",
    ItemStatus.FAILED.value: "失敗",
    ItemStatus.CANCELLED.value: "中断",
}

ITEM_ID_MIME = "application/x-claude-symphony-item-id"


class CardWidget(QFrame):
    """Small kanban card that delegates all actions to the injected controller."""

    selected = Signal(str)
    startRequested = Signal(str, str)

    def __init__(
        self,
        item: Item,
        controller,
        parent=None,
        busy_checker: Optional[Callable[[str], bool]] = None,
    ) -> None:
        super().__init__(parent)
        self.item = item
        self.controller = controller
        self._busy_checker = busy_checker
        self._drag_start_pos: Optional[QPoint] = None

        self.setObjectName("cardWidget")
        self.setFrameShape(QFrame.StyledPanel)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        # 状態は QSS の property セレクタで色付け（左スパイン＝指揮棒、バッジ）
        self.setProperty("status", item.status)

        self.title_label = QLabel(item.title)
        self.title_label.setObjectName("cardTitle")
        self.title_label.setWordWrap(True)

        status_text = STATUS_LABELS.get(item.status, item.status)
        self.status_badge = QLabel(status_text)
        self.status_badge.setObjectName("statusBadge")
        self.status_badge.setProperty("status", item.status)

        self.start_button = QPushButton("▶ 起動")
        self.start_button.setObjectName("startButton")
        self.start_button.clicked.connect(self._on_start_clicked)
        self.start_button.setEnabled(not self._is_project_busy())

        footer = QHBoxLayout()
        footer.addWidget(self.status_badge)
        footer.addStretch(1)
        footer.addWidget(self.start_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(8)
        layout.addWidget(self.title_label)
        layout.addLayout(footer)

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt override
        self.selected.emit(self.item.id)
        if event.button() == Qt.LeftButton:
            self._drag_start_pos = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt override
        if not (event.buttons() & Qt.LeftButton) or self._drag_start_pos is None:
            super().mouseMoveEvent(event)
            return
        distance = (event.position().toPoint() - self._drag_start_pos).manhattanLength()
        if distance < QApplication.startDragDistance():
            super().mouseMoveEvent(event)
            return

        mime = QMimeData()
        mime.setData(ITEM_ID_MIME, QByteArray(self.item.id.encode("utf-8")))
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.MoveAction)

    def _is_project_busy(self) -> bool:
        if self._busy_checker is not None:
            return bool(self._busy_checker(self.item.project_id))
        checker = getattr(self.controller, "is_project_busy", None)
        return bool(checker(self.item.project_id)) if checker is not None else False

    def _on_start_clicked(self) -> None:
        self.startRequested.emit(self.item.id, self.item.skill_type)
        result = self.controller.start_skill(self.item.id, self.item.skill_type)
        if result is False:
            return
