"""
Tests for InputResolver
"""
import pytest
from orchestrator.input_resolver import InputResolver


@pytest.fixture
def resolver():
    responses = iter(["my-value", "another-value", ""])
    return InputResolver(ask_fn=lambda q: next(responses))


def test_resolve_with_recommended_outputs(resolver):
    skill = {
        "name": "test-skill",
        "description": "Test",
        "content": "---\nname: test-skill\n---\n## Inputs\n- `input_file` (required): Path to input\n",
    }
    recommended = {"input_file": "data.csv"}
    resolved = resolver.resolve(skill, recommended, confirmed=True)
    assert resolved["input_file"] == "data.csv"


def test_resolve_without_recommended(resolver):
    skill = {
        "name": "test-skill",
        "description": "Test",
        "content": "---\nname: test-skill\n---\n## Inputs\n- `input_file` (required): Path to input\n",
    }
    resolved = resolver.resolve(skill, {}, confirmed=False)
    assert "input_file" in resolved


def test_resolve_ignores_recommended_if_not_confirmed():
    answers = iter(["user-provided-value"])
    resolver = InputResolver(ask_fn=lambda q: next(answers))
    skill = {
        "name": "test-skill",
        "description": "Test",
        "content": "---\nname: test-skill\n---\n## Inputs\n- `input_file` (required): Path to input\n",
    }
    recommended = {"input_file": "data.csv"}
    resolved = resolver.resolve(skill, recommended, confirmed=False)
    # Should ask user since confirmed=False
    assert resolved["input_file"] == "user-provided-value"
