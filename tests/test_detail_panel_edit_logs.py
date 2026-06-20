"""UC3（編集 UI）/ UC5（永続ログ tail）の DetailPanel テスト（D24 統合レビュー対応）。"""
from __future__ import annotations

from typing import List

from PySide6.QtCore import QObject, Signal

from app.core.models import Item, ItemStatus
from app.ui.detail_panel import DetailPanel


class DummyController(QObject):
    logEmitted = Signal(str, dict)
    statusChanged = Signal(str, str)

    def __init__(self, logs=None):
        super().__init__()
        self.updates: List[tuple] = []
        self._logs = logs or []

    def update_item(self, item_id, changes):
        self.updates.append((item_id, changes))

    def read_logs(self, item_id, limit=None):
        return list(self._logs)

    # DetailPanel が呼びうる他メソッド（未使用時の安全側）
    def start_skill(self, *a, **k):
        return True

    def send_input(self, *a, **k):
        return None

    def stop(self, *a, **k):
        return None


def _item(**kw):
    base = dict(
        id="item_1",
        project_id="proj_1",
        title="設計",
        column="design",
        skill_type="harness-design",
        status=ItemStatus.PENDING.value,
        metadata={"description": "初期説明"},
    )
    base.update(kw)
    return Item(**base)


def test_show_item_restores_persisted_log_tail(qtbot):
    logs = [
        {"type": "assistant", "message": {"content": "started"}},
        {"type": "result", "result": "done"},
    ]
    ctrl = DummyController(logs=logs)
    panel = DetailPanel(ctrl)
    qtbot.addWidget(panel)

    panel.show_item(_item())

    shown = panel.log_view.toPlainText()
    assert "started" in shown  # UC5: 保存済みログが復元される


def test_edit_save_calls_update_item_with_title_and_description(qtbot):
    ctrl = DummyController()
    panel = DetailPanel(ctrl)
    qtbot.addWidget(panel)
    panel.show_item(_item())

    panel.title_edit.setText("設計（改）")
    panel.desc_edit.setText("更新後の説明")
    panel.save_button.click()

    assert len(ctrl.updates) == 1
    item_id, changes = ctrl.updates[0]
    assert item_id == "item_1"
    assert changes["title"] == "設計（改）"
    assert changes["metadata"]["description"] == "更新後の説明"
    # UC3: status は変更対象に含めない（D24 Low-1 と整合）
    assert "status" not in changes


def test_edit_save_ignored_when_title_blank(qtbot):
    ctrl = DummyController()
    panel = DetailPanel(ctrl)
    qtbot.addWidget(panel)
    panel.show_item(_item())

    panel.title_edit.setText("   ")
    panel.save_button.click()

    assert ctrl.updates == []


def test_status_update_does_not_overwrite_inprogress_edit(qtbot):
    # D25 Low-2: 実行 status 更新で編集途中の入力が消えないこと
    ctrl = DummyController()
    panel = DetailPanel(ctrl)
    qtbot.addWidget(panel)
    panel.show_item(_item())

    panel.title_edit.setText("編集途中タイトル")
    panel.desc_edit.setText("編集途中の説明")
    # 実行状態が変わって itemUpdated 相当が届く
    panel.update_item(_item(status=ItemStatus.IN_PROGRESS.value))

    assert panel.title_edit.text() == "編集途中タイトル"
    assert panel.desc_edit.text() == "編集途中の説明"


def test_show_item_passes_tail_limit(qtbot):
    captured = {}

    class LimitController(DummyController):
        def read_logs(self, item_id, limit=None):
            captured["limit"] = limit
            return []

    panel = DetailPanel(LimitController())
    qtbot.addWidget(panel)
    panel.show_item(_item())

    assert captured["limit"] == DetailPanel.LOG_TAIL_LIMIT


def test_noise_logs_are_filtered_out(qtbot):
    # D26: 配管ログ（フック/メトリクス/init/null）は表示せず、本文だけ出す
    ctrl = DummyController()
    panel = DetailPanel(ctrl)
    qtbot.addWidget(panel)
    panel.show_item(_item())

    noise = [
        "null",
        {"hook_event": "SessionStart", "type": "system"},
        {"type": "system", "subtype": "init", "tools": ["a", "b"]},
        {"estimated_tokens": 50, "type": "system", "subtype": "thinking_tokens"},
        {"type": "rate_limit_event", "status": "allowed"},
        {"type": "assistant", "message": {"content": None}},
    ]
    for e in noise:
        panel.append_log(e)
    assert panel.log_view.toPlainText() == ""  # すべて非表示

    # 本文・結果・入力・エラーは表示
    panel.append_log({"type": "assistant", "message": {"content": "設計を作成中"}})
    panel.append_log({"type": "assistant", "message": {"content": [{"type": "text", "text": "ブロック本文"}]}})
    panel.append_log({"type": "user_input", "content": "続けて"})
    panel.append_log({"type": "result", "result": "完了"})
    shown = panel.log_view.toPlainText()
    assert "設計を作成中" in shown
    assert "ブロック本文" in shown
    assert "> 続けて" in shown
    assert "完了" in shown
