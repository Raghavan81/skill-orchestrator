"""
Tests for SkillDetector
"""
import json
import time
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock


@pytest.fixture
def tmp_workspace(tmp_path):
    return tmp_path


@pytest.fixture
def sample_skill_md():
    return """---
name: test-skill
description: A test skill for unit testing
tags:
  - test
  - demo
triggers:
  - run test
  - test skill
---

# Test Skill

This is a test skill.

## Inputs
- `input_file` (required): Path to input file
- `output_dir` (required): Path to output directory
"""


def test_detect_environment_hermes(tmp_workspace, monkeypatch):
    from orchestrator.skill_detector import SkillDetector
    hermes_home = tmp_workspace / ".hermes"
    hermes_home.mkdir()
    monkeypatch.setenv("HERMES_HOME", str(hermes_home))
    monkeypatch.delenv("DATABRICKS_RUNTIME_VERSION", raising=False)
    monkeypatch.delenv("CURSOR_SESSION_ID", raising=False)
    monkeypatch.delenv("GITHUB_COPILOT_TOKEN", raising=False)

    detector = SkillDetector(tmp_workspace)
    assert detector.detect_environment() == "hermes"


def test_detect_environment_databricks(tmp_workspace, monkeypatch):
    from orchestrator.skill_detector import SkillDetector
    monkeypatch.setenv("DATABRICKS_RUNTIME_VERSION", "13.0")

    detector = SkillDetector(tmp_workspace)
    assert detector.detect_environment() == "databricks"


def test_detect_environment_cursor(tmp_workspace, monkeypatch):
    from orchestrator.skill_detector import SkillDetector
    monkeypatch.delenv("DATABRICKS_RUNTIME_VERSION", raising=False)
    monkeypatch.setenv("CURSOR_SESSION_ID", "abc123")

    detector = SkillDetector(tmp_workspace)
    assert detector.detect_environment() == "cursor"


def test_parse_skill_metadata(tmp_workspace, sample_skill_md):
    from orchestrator.skill_detector import SkillDetector

    skill_dir = tmp_workspace / "skills" / "test-skill"
    skill_dir.mkdir(parents=True)
    skill_path = skill_dir / "SKILL.md"
    skill_path.write_text(sample_skill_md)

    detector = SkillDetector(tmp_workspace)
    metadata = detector._parse_skill_metadata(skill_path)

    assert metadata is not None
    assert metadata["name"] == "test-skill"
    assert metadata["description"] == "A test skill for unit testing"
    assert "test" in metadata["tags"]
    assert "demo" in metadata["tags"]


def test_search_skills_keyword_match(tmp_workspace, sample_skill_md):
    from orchestrator.skill_detector import SkillDetector

    skill_dir = tmp_workspace / "skills" / "test-skill"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(sample_skill_md)

    detector = SkillDetector(tmp_workspace)
    results = detector.search_skills("test demo", top_n=3)

    assert len(results) >= 1
    assert results[0]["name"] == "test-skill"


def test_search_skills_no_match(tmp_workspace, sample_skill_md):
    from orchestrator.skill_detector import SkillDetector

    skill_dir = tmp_workspace / "skills" / "test-skill"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(sample_skill_md)

    detector = SkillDetector(tmp_workspace)
    results = detector.search_skills("deploy kubernetes production", top_n=3)

    assert len(results) == 0


def test_cache_is_saved(tmp_workspace, sample_skill_md):
    from orchestrator.skill_detector import SkillDetector

    skill_dir = tmp_workspace / "skills" / "test-skill"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(sample_skill_md)

    detector = SkillDetector(tmp_workspace)
    detector.get_registry(force_refresh=True)

    assert detector.cache_path.exists()
    cache = json.loads(detector.cache_path.read_text())
    assert len(cache["skills"]) >= 1


def test_cache_ttl_expired(tmp_workspace, sample_skill_md):
    from orchestrator.skill_detector import SkillDetector

    skill_dir = tmp_workspace / "skills" / "test-skill"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(sample_skill_md)

    detector = SkillDetector(tmp_workspace, cache_ttl=1)
    detector.get_registry(force_refresh=True)

    # Expire the cache
    time.sleep(2)
    assert not detector._is_cache_valid()
