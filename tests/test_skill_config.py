from __future__ import annotations

import json

import pytest

from app.core.skill_config import SkillConfig, SkillConfigError


def test_resolve_slash_and_base_flags_from_config() -> None:
    config = SkillConfig()

    assert config.resolve_slash("task-planner") == "/task-planner-reviewer"
    assert config.base_flags() == [
        "--input-format",
        "stream-json",
        "--output-format",
        "stream-json",
        "--verbose",
        "--permission-mode",
        "acceptEdits",
    ]


def test_unknown_skill_type_raises(tmp_path) -> None:
    path = tmp_path / "skills.json"
    path.write_text(json.dumps({"base_flags": [], "known": {"slash": "/known"}}), encoding="utf-8")
    config = SkillConfig(str(path))

    with pytest.raises(SkillConfigError):
        config.resolve_slash("missing")


def test_missing_base_flags_raises(tmp_path) -> None:
    path = tmp_path / "skills.json"
    path.write_text(json.dumps({"known": {"slash": "/known"}}), encoding="utf-8")

    with pytest.raises(SkillConfigError):
        SkillConfig(str(path))
