from __future__ import annotations

from typing import Optional, Tuple

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)


SKILL_TYPES = {
    "design": [
        ("harness-design", "設計"),
        ("design-review", "設計レビュー"),
    ],
    "breakdown": [
        ("task-planner", "タスク分解"),
        ("task-review", "タスクレビュー"),
    ],
    "implementation": [
        ("harness-implement", "実装"),
        ("impl-review", "実装レビュー"),
    ],
}


class NewProjectDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("新規プロジェクト")

        self.name_edit = QLineEdit()
        self.name_edit.setObjectName("projectNameEdit")
        self.vault_edit = QLineEdit()
        self.vault_edit.setObjectName("vaultRootEdit")
        browse_button = QPushButton("参照")
        browse_button.clicked.connect(self._browse_vault)

        vault_row = QHBoxLayout()
        vault_row.addWidget(self.vault_edit, 1)
        vault_row.addWidget(browse_button)

        form = QFormLayout()
        form.addRow("名前", self.name_edit)
        form.addRow("Vault", vault_row)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def values(self) -> Tuple[str, str]:
        return self.name_edit.text().strip(), self.vault_edit.text().strip()

    def _browse_vault(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Vault を選択")
        if path:
            self.vault_edit.setText(path)

    def _validate_and_accept(self) -> None:
        name, vault_root = self.values()
        if not name:
            QMessageBox.warning(self, "入力エラー", "プロジェクト名を入力してください。")
            return
        if not vault_root:
            QMessageBox.warning(self, "入力エラー", "Vault のパスを入力してください。")
            return
        self.accept()

    @staticmethod
    def get_values(parent=None) -> Optional[Tuple[str, str]]:
        dialog = NewProjectDialog(parent)
        if dialog.exec() == QDialog.Accepted:
            return dialog.values()
        return None


class AddItemDialog(QDialog):
    def __init__(self, column: str, parent=None) -> None:
        super().__init__(parent)
        self.column = column
        self.setWindowTitle("アイテム追加")

        self.title_edit = QLineEdit()
        self.title_edit.setObjectName("itemTitleEdit")
        self.skill_combo = QComboBox()
        self.skill_combo.setObjectName("skillTypeCombo")
        for skill_type, label in SKILL_TYPES.get(column, []):
            self.skill_combo.addItem(label, skill_type)

        form = QFormLayout()
        form.addRow("タイトル", self.title_edit)
        form.addRow("Skill", self.skill_combo)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def values(self) -> Tuple[str, str]:
        return self.title_edit.text().strip(), str(self.skill_combo.currentData() or "")

    def _validate_and_accept(self) -> None:
        title, skill_type = self.values()
        if not title:
            QMessageBox.warning(self, "入力エラー", "タイトルを入力してください。")
            return
        if not skill_type:
            QMessageBox.warning(self, "入力エラー", "Skill を選択してください。")
            return
        self.accept()

    @staticmethod
    def get_values(column: str, parent=None) -> Optional[Tuple[str, str]]:
        dialog = AddItemDialog(column, parent)
        if dialog.exec() == QDialog.Accepted:
            return dialog.values()
        return None
