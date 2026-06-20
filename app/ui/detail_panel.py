from __future__ import annotations

import json
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.core.models import Item, ItemStatus


class DetailPanel(QWidget):
    """Log viewer and running-session controls for the selected item."""

    LOG_TAIL_LIMIT = 500  # UC5: 詳細表示時に復元するログの末尾件数

    def __init__(self, controller, parent=None) -> None:
        super().__init__(parent)
        self.controller = controller
        self.item: Optional[Item] = None

        self.title_label = QLabel("Detail")
        self.title_label.setObjectName("detailTitle")
        self.title_label.setStyleSheet("font-weight: 700;")

        self.start_button = QPushButton("▶ 起動")
        self.start_button.setObjectName("detailStartButton")
        self.start_button.clicked.connect(self._on_start)

        self.stop_button = QPushButton("■ 停止")
        self.stop_button.setObjectName("stopButton")
        self.stop_button.clicked.connect(self._on_stop)

        header = QHBoxLayout()
        header.addWidget(self.title_label, 1)
        header.addWidget(self.start_button)
        header.addWidget(self.stop_button)

        # UC3: title / description（metadata）編集欄
        self.title_edit = QLineEdit()
        self.title_edit.setObjectName("titleEdit")
        self.desc_edit = QLineEdit()
        self.desc_edit.setObjectName("descEdit")
        self.save_button = QPushButton("保存")
        self.save_button.setObjectName("saveButton")
        self.save_button.clicked.connect(self._on_save)

        edit_row = QHBoxLayout()
        edit_row.addWidget(QLabel("タイトル:"))
        edit_row.addWidget(self.title_edit, 1)
        edit_row.addWidget(QLabel("説明:"))
        edit_row.addWidget(self.desc_edit, 1)
        edit_row.addWidget(self.save_button)

        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("logView")
        self.log_view.setReadOnly(True)
        self.log_view.setMinimumHeight(160)

        self.input_edit = QLineEdit()
        self.input_edit.setObjectName("inputEdit")
        self.input_edit.returnPressed.connect(self._on_send_input)
        self.send_button = QPushButton("送信")
        self.send_button.setObjectName("sendButton")
        self.send_button.clicked.connect(self._on_send_input)

        input_row = QHBoxLayout()
        input_row.addWidget(QLabel("入力:"))
        input_row.addWidget(self.input_edit, 1)
        input_row.addWidget(self.send_button)

        layout = QVBoxLayout(self)
        layout.addLayout(header)
        layout.addLayout(edit_row)
        layout.addWidget(self.log_view)
        layout.addLayout(input_row)
        self._apply_running_state(False)

    @staticmethod
    def _description_of(item: Item) -> str:
        meta = getattr(item, "metadata", None)
        if isinstance(meta, dict):
            return str(meta.get("description", ""))
        return ""

    def show_item(self, item: Item) -> None:
        self.item = item
        self.title_label.setText(f"Detail: {item.title}")
        self.title_edit.setText(item.title)
        self.desc_edit.setText(self._description_of(item))
        # UC5: 保存済みログ tail を復元してから表示
        self.log_view.clear()
        reader = getattr(self.controller, "read_logs", None)
        if callable(reader):
            for entry in reader(item.id, limit=self.LOG_TAIL_LIMIT) or []:
                self.append_log(entry)
        self._apply_running_state(item.status == ItemStatus.IN_PROGRESS.value)

    def update_item(self, item: Item) -> None:
        if self.item is None or self.item.id != item.id:
            return
        self.item = item
        self.title_label.setText(f"Detail: {item.title}")
        # 編集欄は show_item で seed した「作業中コピー」。実行 status 更新等で
        # 上書きすると編集途中の入力が消えるため、ここでは再セットしない（D25 Low-2）。
        self._apply_running_state(item.status == ItemStatus.IN_PROGRESS.value)

    def _on_save(self) -> None:
        if self.item is None:
            return
        title = self.title_edit.text().strip()
        if not title:
            return
        metadata = dict(self.item.metadata) if isinstance(self.item.metadata, dict) else {}
        metadata["description"] = self.desc_edit.text()
        self.controller.update_item(self.item.id, {"title": title, "metadata": metadata})

    def set_status(self, item_id: str, item_status: str) -> None:
        if self.item is None or self.item.id != item_id:
            return
        self.item.status = item_status
        self._apply_running_state(item_status == ItemStatus.IN_PROGRESS.value)

    # 表示しない stream-json の配管ログ（D26）
    _NOISE_TYPES = {"system", "rate_limit_event"}
    _NOISE_SUBTYPES = {"thinking_tokens", "init", "hook_started", "hook_response", "hook_progress"}

    @staticmethod
    def _content_to_text(content) -> str:
        """assistant content（str / content blocks の list / dict）を表示文字列へ。"""
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            parts = []
            for block in content:
                if isinstance(block, dict):
                    if isinstance(block.get("text"), str):
                        parts.append(block["text"])
                    elif block.get("type") == "tool_use":
                        parts.append("[tool: %s]" % block.get("name", ""))
                elif isinstance(block, str):
                    parts.append(block)
            return "\n".join(p for p in parts if p)
        if isinstance(content, dict) and isinstance(content.get("content"), str):
            return content["content"]
        return ""

    @classmethod
    def _displayable_text(cls, entry):
        """意味のある内容だけを返す。配管ログ・空・null は None（非表示）。"""
        if not isinstance(entry, dict):
            text = str(entry).strip()
            return None if text.lower() in ("", "null", "none") else text
        # フック・メトリクス・init などのノイズは捨てる
        if "hook_event" in entry or "hook_name" in entry:
            return None
        if entry.get("type") in cls._NOISE_TYPES:
            return None
        if entry.get("subtype") in cls._NOISE_SUBTYPES:
            return None

        etype = entry.get("type")
        if etype == "user_input":
            text = entry.get("content")
            return ("> " + text.strip()) if isinstance(text, str) and text.strip() else None

        message = entry.get("message")
        if isinstance(message, dict):
            text = cls._content_to_text(message.get("content")).strip()
            return text or None
        if isinstance(message, str) and message.strip():
            return message.strip()

        if etype == "result":
            result = entry.get("result")
            return result.strip() if isinstance(result, str) and result.strip() else None
        if etype == "error" or entry.get("is_error"):
            text = cls._content_to_text(entry.get("error") or entry.get("message")).strip()
            return ("⚠ " + text) if text else None
        return None

    def append_log(self, entry) -> None:
        text = self._displayable_text(entry)
        if not text:
            return
        self.log_view.appendPlainText(text)
        scrollbar = self.log_view.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def _apply_running_state(self, running: bool) -> None:
        self.input_edit.setEnabled(running)
        self.send_button.setEnabled(running)
        self.stop_button.setEnabled(running)

    def _on_send_input(self) -> None:
        if self.item is None or self.item.status != ItemStatus.IN_PROGRESS.value:
            return
        text = self.input_edit.text().strip()
        if not text:
            return
        self.controller.send_input(self.item.id, text)
        self.input_edit.clear()

    def _on_stop(self) -> None:
        if self.item is None or self.item.status != ItemStatus.IN_PROGRESS.value:
            return
        self.controller.stop(self.item.id)

    def _on_start(self) -> None:
        if self.item is None:
            return
        self.controller.start_skill(self.item.id, self.item.skill_type)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - Qt override
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and self.input_edit.hasFocus():
            self._on_send_input()
            return
        super().keyPressEvent(event)
