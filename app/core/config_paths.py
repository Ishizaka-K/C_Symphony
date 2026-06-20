from __future__ import annotations

import os


DEFAULT_HOME = os.path.expanduser("~/.claude")
DEFAULT_VAULT_ROOT = os.path.expanduser("~/Documents/Blog/ObsidianVault")


def claude_symphony_home() -> str:
    return os.path.abspath(os.path.expanduser(os.environ.get("CLAUDE_SYMPHONY_HOME", DEFAULT_HOME)))


def claude_symphony_vault_root() -> str:
    return os.path.abspath(
        os.path.expanduser(os.environ.get("CLAUDE_SYMPHONY_VAULT_ROOT", DEFAULT_VAULT_ROOT))
    )


def projects_dir(home: str = None) -> str:
    return os.path.join(home or claude_symphony_home(), "projects")


def project_dir(project_id: str, home: str = None) -> str:
    return os.path.join(projects_dir(home), project_id)


def executions_dir(project_id: str, home: str = None) -> str:
    return os.path.join(project_dir(project_id, home), "executions")


def state_file(project_id: str, home: str = None) -> str:
    return os.path.join(project_dir(project_id, home), "state.json")
