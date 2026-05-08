"""
Tests for StateManager
"""
import pytest
from pathlib import Path


@pytest.fixture
def tmp_workspace(tmp_path):
    return tmp_path


@pytest.fixture
def manager(tmp_workspace):
    from orchestrator.state_manager import StateManager
    return StateManager(tmp_workspace, "test-project")


def test_create_state(manager):
    state = manager.create("Build a data pipeline", "hermes")
    assert state["project_name"] == "test-project"
    assert state["user_goal"] == "Build a data pipeline"
    assert state["environment"] == "hermes"
    assert state["current_phase"] == "running"
    assert state["skills_executed"] == []
    assert state["pipeline"] == []


def test_state_persists(manager):
    manager.create("Build a data pipeline", "hermes")
    assert manager.exists()
    loaded = manager.load()
    assert loaded["project_name"] == "test-project"


def test_start_skill(manager):
    state = manager.create("Build a pipeline", "hermes")
    state = manager.start_skill(state, "data-engineering", {"input_file": "data.csv"})
    assert state["current_skill"]["skill_name"] == "data-engineering"
    assert state["current_skill"]["status"] == "in_progress"
    assert len(state["pipeline"]) == 1


def test_complete_skill(manager):
    state = manager.create("Build a pipeline", "hermes")
    state = manager.start_skill(state, "data-engineering", {"input_file": "data.csv"})
    state = manager.complete_skill(state, {"output_file": "processed.csv"})
    assert state["current_skill"] is None
    assert len(state["skills_executed"]) == 1
    assert state["skills_executed"][0]["status"] == "completed"
    assert state["pipeline"][0]["status"] == "completed"


def test_fail_and_retry(manager):
    state = manager.create("Build a pipeline", "hermes")
    state = manager.start_skill(state, "data-engineering", {})
    state = manager.fail_skill(state, "Connection error", retry=True)
    assert state["current_skill"]["status"] == "retrying"
    assert state["current_skill"]["retries"] == 1


def test_pause_and_resume(manager):
    state = manager.create("Build a pipeline", "hermes")
    state = manager.start_skill(state, "data-engineering", {})
    state = manager.pause_skill(state)
    assert state["current_skill"]["status"] == "paused"

    state = manager.resume_skill(state)
    assert state["current_skill"]["status"] == "in_progress"


def test_get_all_outputs(manager):
    state = manager.create("Build a pipeline", "hermes")
    state = manager.start_skill(state, "data-engineering", {})
    state = manager.complete_skill(state, {"output_file": "processed.csv"})
    state = manager.start_skill(state, "data-analysis", {})
    state = manager.complete_skill(state, {"report": "analysis.json"})

    outputs = manager.get_all_outputs(state)
    assert "data-engineering" in outputs
    assert "data-analysis" in outputs
    assert outputs["data-engineering"]["output_file"] == "processed.csv"


def test_pipeline_summary(manager):
    state = manager.create("Build a pipeline", "hermes")
    state = manager.start_skill(state, "data-engineering", {})
    state = manager.complete_skill(state, {})
    state = manager.start_skill(state, "data-analysis", {})

    summary = manager.get_pipeline_summary(state)
    assert "data-engineering" in summary
    assert "data-analysis" in summary
    assert "completed" in summary
    assert "in_progress" in summary
