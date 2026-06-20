"""Claude Symphony のビジュアルテーマ（D27: Conductor's Console）。

「AI スキルの楽章を指揮するコンソール」という方向で統一する。
夜の指揮台＝深いスレート地に真鍮(brass)の差し色、譜面の紙色のインク。
スタイルは Qt Style Sheet(QSS) で一元適用する。
"""
from __future__ import annotations

from PySide6.QtGui import QFont

# --- パレット（4-6 の named hex）---
STAGE = "#14161B"          # 背景（暗いステージ）
SURFACE = "#1C1F27"        # パネル/カード面
SURFACE_RAISED = "#232732"  # hover/隆起
COLUMN_BG = "#181B22"      # 列の溝
INK = "#ECE7DA"            # 主テキスト（譜面の紙色）
MUTED = "#969CA8"          # 副次テキスト
BRASS = "#C9A24A"          # 差し色（真鍮）
BRASS_DIM = "#8A7634"
LINE = "#2A2F3A"           # 罫線

# 状態色（待機/実行/完了/失敗/取消）
STATUS_COLORS = {
    "pending": "#7A828F",
    "in_progress": BRASS,
    "completed": "#6FAE7E",
    "failed": "#D0726B",
    "cancelled": "#8A8F99",
}

# --- タイプ（役割ごとに 2+ フェイス）---
DISPLAY_FAMILY = '"Iowan Old Style", "Palatino", "Hoefler Text", serif'
BODY_FAMILY = '"Avenir Next", "Helvetica Neue", system-ui, sans-serif'
MONO_FAMILY = '"Menlo", "SF Mono", monospace'

# 楽章番号（設計→分解→実装は順序＝楽章なので番号が情報になる）
MOVEMENT_NUMERALS = {"design": "I", "breakdown": "II", "implementation": "III"}


def status_color(status: str) -> str:
    return STATUS_COLORS.get(status, MUTED)


STYLESHEET = f"""
QWidget {{
    background: {STAGE};
    color: {INK};
    font-family: {BODY_FAMILY};
    font-size: 13px;
}}

/* ── 指揮台バー（ツールバー）── */
QToolBar {{
    background: {STAGE};
    border: none;
    border-bottom: 1px solid {LINE};
    padding: 8px 14px;
    spacing: 10px;
}}
QLabel#wordmark {{
    font-family: {DISPLAY_FAMILY};
    font-size: 20px;
    font-weight: 600;
    color: {INK};
    letter-spacing: 0.5px;
}}
QLabel#wordmark::first-line {{ color: {BRASS}; }}
QLabel#toolbarLabel {{
    color: {MUTED};
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 1px;
}}

QComboBox {{
    background: {SURFACE};
    border: 1px solid {LINE};
    border-radius: 6px;
    padding: 5px 10px;
    color: {INK};
    min-width: 160px;
}}
QComboBox:hover {{ border-color: {BRASS_DIM}; }}
QComboBox::drop-down {{ border: none; width: 18px; }}
QComboBox QAbstractItemView {{
    background: {SURFACE};
    border: 1px solid {LINE};
    selection-background-color: {BRASS_DIM};
    selection-color: {INK};
    outline: none;
}}

/* ── 列（楽章）── */
QFrame#columnFrame {{
    background: {COLUMN_BG};
    border: 1px solid {LINE};
    border-radius: 10px;
}}
QLabel#movementMarker {{
    font-family: {DISPLAY_FAMILY};
    font-size: 22px;
    font-weight: 600;
    color: {BRASS};
    min-width: 28px;
}}
QLabel#columnTitle {{
    font-family: {DISPLAY_FAMILY};
    font-size: 15px;
    color: {INK};
}}
QLabel#columnCount {{
    color: {MUTED};
    background: {SURFACE};
    border: 1px solid {LINE};
    border-radius: 9px;
    padding: 1px 8px;
    font-size: 11px;
}}
QFrame#columnHeaderRule {{
    background: {LINE};
    max-height: 1px;
    min-height: 1px;
    border: none;
}}

QListWidget {{
    background: transparent;
    border: none;
    outline: none;
}}
QListWidget::item {{ border: none; background: transparent; }}
QListWidget::item:selected {{ background: transparent; }}

/* ── カード（楽句）── */
QFrame#cardWidget {{
    background: {SURFACE};
    border: 1px solid {LINE};
    border-left: 3px solid {MUTED};
    border-radius: 8px;
}}
QFrame#cardWidget:hover {{ background: {SURFACE_RAISED}; border-color: {BRASS_DIM}; }}
QFrame#cardWidget[status="pending"]     {{ border-left-color: {STATUS_COLORS['pending']}; }}
QFrame#cardWidget[status="in_progress"] {{ border-left-color: {STATUS_COLORS['in_progress']}; }}
QFrame#cardWidget[status="completed"]   {{ border-left-color: {STATUS_COLORS['completed']}; }}
QFrame#cardWidget[status="failed"]      {{ border-left-color: {STATUS_COLORS['failed']}; }}
QFrame#cardWidget[status="cancelled"]   {{ border-left-color: {STATUS_COLORS['cancelled']}; }}
QLabel#cardTitle {{ color: {INK}; font-weight: 600; font-size: 13px; }}

QLabel#statusBadge {{
    border-radius: 4px;
    padding: 2px 8px;
    font-size: 11px;
    color: {STAGE};
    background: {MUTED};
}}
QLabel#statusBadge[status="pending"]     {{ background: {STATUS_COLORS['pending']}; }}
QLabel#statusBadge[status="in_progress"] {{ background: {STATUS_COLORS['in_progress']}; }}
QLabel#statusBadge[status="completed"]   {{ background: {STATUS_COLORS['completed']}; }}
QLabel#statusBadge[status="failed"]      {{ background: {STATUS_COLORS['failed']}; }}
QLabel#statusBadge[status="cancelled"]   {{ background: {STATUS_COLORS['cancelled']}; }}

/* ── ボタン ── */
QPushButton {{
    background: {SURFACE};
    color: {INK};
    border: 1px solid {LINE};
    border-radius: 6px;
    padding: 5px 12px;
}}
QPushButton:hover {{ border-color: {BRASS_DIM}; background: {SURFACE_RAISED}; }}
QPushButton:disabled {{ color: {MUTED}; border-color: {LINE}; background: {SURFACE}; }}
QPushButton#startButton, QPushButton#detailStartButton {{
    background: transparent;
    color: {BRASS};
    border: 1px solid {BRASS_DIM};
}}
QPushButton#startButton:hover, QPushButton#detailStartButton:hover {{
    background: {BRASS}; color: {STAGE}; border-color: {BRASS};
}}
QPushButton#addButton {{
    background: transparent; color: {MUTED}; border: 1px dashed {LINE};
    font-size: 16px; padding: 2px 10px;
}}
QPushButton#addButton:hover {{ color: {BRASS}; border-color: {BRASS_DIM}; }}
QPushButton#sendButton, QPushButton#saveButton {{
    background: {BRASS}; color: {STAGE}; border: 1px solid {BRASS}; font-weight: 600;
}}
QPushButton#sendButton:hover, QPushButton#saveButton:hover {{ background: #D8B25C; }}
QPushButton#stopButton {{ color: {STATUS_COLORS['failed']}; border-color: {LINE}; background: transparent; }}
QPushButton#stopButton:hover {{ background: {STATUS_COLORS['failed']}; color: {INK}; border-color: {STATUS_COLORS['failed']}; }}

/* ── 詳細パネル（指揮台の譜面）── */
QLabel#detailTitle {{ font-family: {DISPLAY_FAMILY}; font-size: 15px; color: {INK}; }}
QPlainTextEdit#logView {{
    background: #101216;
    color: {INK};
    border: 1px solid {LINE};
    border-radius: 8px;
    font-family: {MONO_FAMILY};
    font-size: 12px;
    padding: 8px;
    selection-background-color: {BRASS_DIM};
}}
QLineEdit {{
    background: {SURFACE};
    color: {INK};
    border: 1px solid {LINE};
    border-radius: 6px;
    padding: 5px 9px;
    selection-background-color: {BRASS_DIM};
}}
QLineEdit:focus {{ border-color: {BRASS_DIM}; }}
QLineEdit:disabled {{ color: {MUTED}; }}

/* ── ダイアログ ── */
QDialog {{ background: {STAGE}; }}
QMessageBox {{ background: {STAGE}; }}

/* ── スクロールバー（細く静かに）── */
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {LINE}; border-radius: 5px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {BRASS_DIM}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar:horizontal {{ height: 0; }}
"""


def apply_theme(app) -> None:
    """QApplication 全体にテーマと既定フォントを適用する。"""
    app.setStyle("Fusion")
    app.setFont(QFont("Avenir Next", 13))
    app.setStyleSheet(STYLESHEET)
