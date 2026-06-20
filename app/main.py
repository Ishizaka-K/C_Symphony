from __future__ import annotations

import os
import sys
from typing import Iterable, Optional, Sequence

from PySide6.QtWidgets import QApplication

from app.controller import AppController
from app.core.skill_config import SkillConfig
from app.core.state import StateManager
from app.runner.skill_runner import SkillRunner
from app.ui.main_window import MainWindow
from app.ui.theme import apply_theme


def create_application(argv: Optional[Sequence[str]] = None) -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication(list(argv) if argv is not None else sys.argv)
    apply_theme(app)
    return app


def build_controller() -> AppController:
    state = StateManager()
    config = SkillConfig()
    runner = SkillRunner(state, config, program=os.environ.get("CLAUDE_CLI", "claude"))
    return AppController(state, config, runner)


def build_main_window(controller: AppController) -> MainWindow:
    return MainWindow(controller)


def load_projects(controller: AppController, window: MainWindow) -> None:
    projects = _safe_list_projects(controller)
    for project in projects:
        window.add_project_option(project)
    if projects:
        controller.switch_project(projects[0].id)


def _safe_list_projects(controller: AppController) -> Iterable[object]:
    try:
        return controller.state.list_projects()
    except Exception as exc:
        controller.errorOccurred.emit(str(exc))
        return []


def run(argv: Optional[Sequence[str]] = None) -> int:
    app = create_application(argv)
    controller = build_controller()
    window = build_main_window(controller)

    app.aboutToQuit.connect(controller.shutdown)
    load_projects(controller, window)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(run())
