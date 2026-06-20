from __future__ import annotations

import json
import os
import tempfile
import threading
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from .config_paths import (
    claude_symphony_home,
    claude_symphony_vault_root,
    executions_dir,
    project_dir,
    projects_dir,
    state_file,
)
from .models import ExecutionStatus, Item, ItemStatus, Project, SkillExecution
from .task_fanout import discover_tasks


class StateError(Exception):
    pass


def _now_iso() -> str:
    return datetime.utcnow().replace(microsecond=0).isoformat() + "Z"


def _new_id(prefix: str) -> str:
    return "%s_%s" % (prefix, uuid.uuid4().hex[:16])


def _default_state(project: Project) -> Dict[str, Any]:
    return {"project": project.to_dict(), "items": [], "executions": []}


class StateManager:
    def __init__(self, home: str = None, vault_root: str = None) -> None:
        self.home = os.path.abspath(os.path.expanduser(home or claude_symphony_home()))
        self.vault_root = os.path.abspath(os.path.expanduser(vault_root or claude_symphony_vault_root()))
        self._locks: Dict[str, threading.Lock] = {}
        self._locks_guard = threading.Lock()

    def _lock_for(self, project_id: str) -> threading.Lock:
        with self._locks_guard:
            lock = self._locks.get(project_id)
            if lock is None:
                lock = threading.Lock()
                self._locks[project_id] = lock
            return lock

    def _ensure_project_dirs(self, project_id: str) -> None:
        os.makedirs(project_dir(project_id, self.home), exist_ok=True)
        os.makedirs(executions_dir(project_id, self.home), exist_ok=True)

    def _normalize_state(self, state: Dict[str, Any]) -> Dict[str, Any]:
        if "project" not in state:
            projects = state.get("projects") or []
            if not projects:
                raise StateError("state is missing project")
            state["project"] = projects[0]
        state.setdefault("items", [])
        state.setdefault("executions", [])
        return state

    def load(self, project_id: str) -> Dict[str, Any]:
        path = state_file(project_id, self.home)
        if not os.path.exists(path):
            raise StateError("project not found: %s" % project_id)
        with self._lock_for(project_id):
            with open(path, "r", encoding="utf-8") as handle:
                return self._normalize_state(json.load(handle))

    def save(self, project_id: str, state: Dict[str, Any]) -> None:
        with self._lock_for(project_id):
            self._save_unlocked(project_id, state)

    def _save_unlocked(self, project_id: str, state: Dict[str, Any]) -> None:
        self._ensure_project_dirs(project_id)
        path = state_file(project_id, self.home)
        fd, tmp_path = tempfile.mkstemp(prefix="state.", suffix=".tmp", dir=os.path.dirname(path), text=True)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(state, handle, ensure_ascii=False, indent=2, sort_keys=True)
                handle.write("\n")
            os.replace(tmp_path, path)
        finally:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)

    def create_project(self, name: str, vault_root: str = None, project_id: str = None) -> Project:
        if not name:
            raise StateError("project name is required")
        pid = project_id or _new_id("proj")
        root = os.path.abspath(os.path.expanduser(vault_root or self.vault_root))
        vault_path = os.path.join(root, name)
        project = Project(id=pid, name=name, vault_path=vault_path, created_at=_now_iso())
        with self._lock_for(pid):
            os.makedirs(os.path.join(vault_path, "Task"), exist_ok=True)
            self._save_unlocked(pid, _default_state(project))
        return project

    def get_project(self, project_id: str) -> Project:
        return Project.from_dict(self.load(project_id)["project"])

    def list_projects(self) -> List[Project]:
        root = projects_dir(self.home)
        if not os.path.isdir(root):
            return []
        projects = []
        for project_id in sorted(os.listdir(root)):
            path = state_file(project_id, self.home)
            if os.path.isfile(path):
                projects.append(self.get_project(project_id))
        return projects

    def add_item(
        self,
        project_id: str,
        title: str,
        column: str,
        skill_type: str,
        metadata: Optional[Dict[str, Any]] = None,
        item_id: str = None,
    ) -> Item:
        if not title:
            raise StateError("item title is required")
        with self._lock_for(project_id):
            state = self._load_unlocked(project_id)
            item = Item(
                id=item_id or _new_id("item"),
                project_id=project_id,
                title=title,
                column=column,
                skill_type=skill_type,
                metadata=dict(metadata or {}),
            )
            state["items"].append(item.to_dict())
            self._save_unlocked(project_id, state)
            return item

    create_item = add_item

    def create_items_from_tasks(
        self,
        source_item_id: str,
        column: str,
        skill_type: str,
        project_id: str = None,
    ) -> List[Item]:
        # pid 解決のみが目的。存在検証はロック内の _item_index_in_state に一本化する。
        pid = project_id or self._find_item(source_item_id)[0]

        with self._lock_for(pid):
            state = self._load_unlocked(pid)
            self._item_index_in_state(state, source_item_id)
            project = Project.from_dict(state["project"])
            tasks = discover_tasks(project.vault_path)

            # 冪等キーは (source_item_id, task_key)。task_path は冪等判定に含めない。
            existing_keys = set()
            for item_data in state["items"]:
                metadata = item_data.get("metadata") or {}
                if metadata.get("source_item_id") == source_item_id:
                    task_key = metadata.get("task_key")
                    if task_key:
                        existing_keys.add(task_key)

            created: List[Item] = []
            for task in tasks:
                if task.key in existing_keys:
                    continue
                item = Item(
                    id=_new_id("item"),
                    project_id=pid,
                    title=task.title,
                    column=column,
                    skill_type=skill_type,
                    metadata={
                        "source_item_id": source_item_id,
                        "task_key": task.key,
                        "task_path": task.path,
                    },
                )
                state["items"].append(item.to_dict())
                created.append(item)
                existing_keys.add(task.key)

            if created:
                self._save_unlocked(pid, state)
            return created

    def get_items(self, project_id: str) -> List[Item]:
        return [Item.from_dict(item) for item in self.load(project_id)["items"]]

    def get_item(self, item_id: str, project_id: str = None) -> Item:
        pid, index, state = self._find_item(item_id, project_id)
        return Item.from_dict(state["items"][index])

    def update_item(self, item_id: str, changes: Dict[str, Any], project_id: str = None) -> Item:
        pid, index, state = self._find_item(item_id, project_id)
        allowed = set(["title", "column", "status", "skill_type", "metadata"])
        unknown = set(changes) - allowed
        if unknown:
            raise StateError("unknown item field: %s" % sorted(unknown)[0])
        with self._lock_for(pid):
            state = self._load_unlocked(pid)
            for current_index, item in enumerate(state["items"]):
                if item["id"] == item_id:
                    index = current_index
                    break
            else:
                raise StateError("item not found: %s" % item_id)
            updated = dict(state["items"][index])
            updated.update(changes)
            state["items"][index] = Item.from_dict(updated).to_dict()
            self._save_unlocked(pid, state)
            return Item.from_dict(state["items"][index])

    def delete_item(self, item_id: str, project_id: str = None) -> None:
        pid, _index, _state = self._find_item(item_id, project_id)
        with self._lock_for(pid):
            state = self._load_unlocked(pid)
            state["items"] = [item for item in state["items"] if item["id"] != item_id]
            state["executions"] = [execution for execution in state["executions"] if execution["item_id"] != item_id]
            self._save_unlocked(pid, state)

    def append_log(self, item_id: str, entry: Dict[str, Any], project_id: str = None) -> Dict[str, Any]:
        pid, _index, _state = self._find_item(item_id, project_id)
        execution = self._latest_execution_for_item(pid, item_id)
        if execution is None:
            raise StateError("execution not found for item: %s" % item_id)
        log_path = os.path.join(executions_dir(pid, self.home), "%s.log" % execution.id)
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        record = dict(entry)
        record.setdefault("timestamp", _now_iso())
        with self._lock_for(pid):
            with open(log_path, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        return record

    def read_logs(self, item_id: str, limit: Optional[int] = None, project_id: str = None) -> List[Dict[str, Any]]:
        """item の最新 execution のログ（JSON Lines）を読み出す（UC5: 永続ログ tail）。

        実行履歴・プロジェクト切替・再起動後でも保存済みログを参照できる。
        limit を指定すると末尾 limit 件（tail）だけ返す。
        """
        pid, _index, _state = self._find_item(item_id, project_id)
        execution = self._latest_execution_for_item(pid, item_id)
        if execution is None:
            return []
        log_path = os.path.join(executions_dir(pid, self.home), "%s.log" % execution.id)
        if not os.path.exists(log_path):
            return []
        entries: List[Dict[str, Any]] = []
        with self._lock_for(pid):
            with open(log_path, "r", encoding="utf-8") as handle:
                for line in handle:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        entries.append(json.loads(line))
                    except ValueError:
                        entries.append({"type": "raw", "text": line})
        if limit is not None and limit > 0:
            return entries[-limit:]
        return entries

    def create_execution(self, item_id: str, skill_type: str = None, project_id: str = None) -> SkillExecution:
        pid, index, state = self._find_item(item_id, project_id)
        with self._lock_for(pid):
            state = self._load_unlocked(pid)
            item = state["items"][index]
            execution = SkillExecution(
                id=_new_id("exec"),
                item_id=item_id,
                skill_type=skill_type or item["skill_type"],
                status=ExecutionStatus.STARTING.value,
                started_at=_now_iso(),
            )
            state["executions"].append(execution.to_dict())
            item["status"] = ItemStatus.IN_PROGRESS.value
            self._save_unlocked(pid, state)
            os.makedirs(executions_dir(pid, self.home), exist_ok=True)
            return execution

    def update_execution_status(
        self,
        item_id: str,
        status: str,
        exit_code: int = None,
        project_id: str = None,
    ) -> SkillExecution:
        pid, _index, _state = self._find_item(item_id, project_id)
        with self._lock_for(pid):
            state = self._load_unlocked(pid)
            item_index = self._item_index_in_state(state, item_id)
            execution_index = self._latest_execution_index_in_state(state, item_id)
            if execution_index is None:
                execution = SkillExecution(
                    id=_new_id("exec"),
                    item_id=item_id,
                    skill_type=state["items"][item_index]["skill_type"],
                    status=ExecutionStatus.STARTING.value,
                    started_at=_now_iso(),
                )
                state["executions"].append(execution.to_dict())
                execution_index = len(state["executions"]) - 1
            execution_dict = dict(state["executions"][execution_index])
            execution_dict["status"] = status
            if exit_code is not None:
                execution_dict["exit_code"] = exit_code
            if status in (
                ExecutionStatus.COMPLETED.value,
                ExecutionStatus.FAILED.value,
                ExecutionStatus.CANCELLED.value,
            ):
                execution_dict["completed_at"] = _now_iso()
                state["items"][item_index]["status"] = status
            elif status in (ExecutionStatus.STARTING.value, ExecutionStatus.RUNNING.value):
                state["items"][item_index]["status"] = ItemStatus.IN_PROGRESS.value
            else:
                raise StateError("unknown execution status: %s" % status)
            state["executions"][execution_index] = SkillExecution.from_dict(execution_dict).to_dict()
            self._save_unlocked(pid, state)
            return SkillExecution.from_dict(state["executions"][execution_index])

    def _load_unlocked(self, project_id: str) -> Dict[str, Any]:
        path = state_file(project_id, self.home)
        if not os.path.exists(path):
            raise StateError("project not found: %s" % project_id)
        with open(path, "r", encoding="utf-8") as handle:
            return self._normalize_state(json.load(handle))

    def _find_item(self, item_id: str, project_id: str = None) -> Tuple[str, int, Dict[str, Any]]:
        if project_id is not None:
            state = self.load(project_id)
            return project_id, self._item_index_in_state(state, item_id), state
        root = projects_dir(self.home)
        if not os.path.isdir(root):
            raise StateError("item not found: %s" % item_id)
        for pid in sorted(os.listdir(root)):
            path = state_file(pid, self.home)
            if not os.path.isfile(path):
                continue
            state = self.load(pid)
            for index, item in enumerate(state["items"]):
                if item.get("id") == item_id:
                    return pid, index, state
        raise StateError("item not found: %s" % item_id)

    def _item_index_in_state(self, state: Dict[str, Any], item_id: str) -> int:
        for index, item in enumerate(state["items"]):
            if item.get("id") == item_id:
                return index
        raise StateError("item not found: %s" % item_id)

    def _latest_execution_index_in_state(self, state: Dict[str, Any], item_id: str) -> Optional[int]:
        for index in range(len(state["executions"]) - 1, -1, -1):
            if state["executions"][index].get("item_id") == item_id:
                return index
        return None

    def _latest_execution_for_item(self, project_id: str, item_id: str) -> Optional[SkillExecution]:
        state = self.load(project_id)
        index = self._latest_execution_index_in_state(state, item_id)
        if index is None:
            return None
        return SkillExecution.from_dict(state["executions"][index])
