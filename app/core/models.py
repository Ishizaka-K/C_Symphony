from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Dict, Optional


class ItemStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ExecutionStatus(str, Enum):
    STARTING = "starting"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


def _enum_value(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    return value


@dataclass
class Project:
    id: str
    name: str
    vault_path: str
    created_at: str
    status: str = "active"

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        return cls(
            id=data["id"],
            name=data["name"],
            vault_path=data["vault_path"],
            created_at=data["created_at"],
            status=data.get("status", "active"),
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Item:
    id: str
    project_id: str
    title: str
    column: str
    skill_type: str
    status: str = ItemStatus.PENDING.value
    metadata: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Item":
        return cls(
            id=data["id"],
            project_id=data["project_id"],
            title=data["title"],
            column=data["column"],
            skill_type=data["skill_type"],
            status=_enum_value(data.get("status", ItemStatus.PENDING.value)),
            metadata=dict(data.get("metadata") or {}),
        )

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["status"] = _enum_value(data["status"])
        return data


@dataclass
class SkillExecution:
    id: str
    item_id: str
    skill_type: str
    status: str = ExecutionStatus.STARTING.value
    started_at: str = ""
    completed_at: Optional[str] = None
    exit_code: Optional[int] = None

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SkillExecution":
        return cls(
            id=data["id"],
            item_id=data["item_id"],
            skill_type=data["skill_type"],
            status=_enum_value(data.get("status", ExecutionStatus.STARTING.value)),
            started_at=data.get("started_at", ""),
            completed_at=data.get("completed_at"),
            exit_code=data.get("exit_code"),
        )

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["status"] = _enum_value(data["status"])
        return data
