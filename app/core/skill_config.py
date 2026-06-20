from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional


class SkillConfigError(Exception):
    pass


class SkillConfig:
    def __init__(self, path: str = None) -> None:
        root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
        self.path = path or os.path.join(root, "config", "skills.json")
        self._data = self._load()

    def _load(self) -> Dict[str, Any]:
        with open(self.path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            raise SkillConfigError("skills config must be a JSON object")
        if "base_flags" not in data or not isinstance(data["base_flags"], list):
            raise SkillConfigError("skills config must define base_flags")
        return data

    def resolve_slash(self, skill_type: str) -> str:
        entry = self._data.get(skill_type)
        if not isinstance(entry, dict) or not entry.get("slash"):
            raise SkillConfigError("unknown skill_type: %s" % skill_type)
        return str(entry["slash"])

    def fanout_target(self, skill_type: str) -> Optional[Dict[str, str]]:
        entry = self._data.get(skill_type)
        if not isinstance(entry, dict):
            return None

        target = entry.get("fanout")
        if target is None:
            return None
        if not isinstance(target, dict):
            raise SkillConfigError("invalid fanout config for skill_type: %s" % skill_type)

        column = target.get("column")
        target_skill_type = target.get("skill_type")
        if not column or not target_skill_type:
            raise SkillConfigError("invalid fanout config for skill_type: %s" % skill_type)
        return {"column": str(column), "skill_type": str(target_skill_type)}

    def base_flags(self) -> List[str]:
        return [str(flag) for flag in self._data["base_flags"]]
