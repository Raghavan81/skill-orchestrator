"""
state_manager.py
----------------
Manages workflow state persistence.
Saves and loads state.json to/from {workspace}/.orchestrator/{project-name}/state.json
"""

import json
import time
from pathlib import Path
from typing import Optional
from datetime import datetime, timezone


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class StateManager:
    """
    Handles saving and loading workflow state for a named project.
    State is stored at: {workspace}/.orchestrator/{project_name}/state.json
    """

    def __init__(self, workspace: Path, project_name: str):
        self.workspace    = workspace
        self.project_name = project_name
        self.state_dir    = workspace / ".orchestrator" / project_name
        self.state_path   = self.state_dir / "state.json"

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def exists(self) -> bool:
        """Check if a saved workflow state exists for this project."""
        return self.state_path.exists()

    def create(self, user_goal: str, environment: str) -> dict:
        """
        Create a new workflow state for the project.
        Returns the initial state dict.
        """
        state = {
            "project_name":     self.project_name,
            "user_goal":        user_goal,
            "environment":      environment,
            "created_at":       _now_iso(),
            "updated_at":       _now_iso(),
            "current_phase":    "running",
            "skills_executed":  [],
            "current_skill":    None,
            "pipeline":         [],
            "context":          {},
        }
        self._write(state)
        return state

    def load(self) -> Optional[dict]:
        """Load the workflow state from disk. Returns None if not found."""
        if not self.state_path.exists():
            return None
        try:
            return json.loads(self.state_path.read_text(encoding="utf-8"))
        except Exception:
            return None

    def save(self, state: dict) -> None:
        """Save the workflow state to disk."""
        state["updated_at"] = _now_iso()
        self._write(state)

    def _write(self, state: dict) -> None:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")

    # ------------------------------------------------------------------
    # State Mutations
    # ------------------------------------------------------------------

    def start_skill(self, state: dict, skill_name: str, inputs: dict) -> dict:
        """Mark a skill as starting in the state."""
        state["current_skill"] = {
            "skill_name": skill_name,
            "status":     "in_progress",
            "inputs":     inputs,
            "outputs":    None,
            "started_at": _now_iso(),
            "retries":    0,
        }
        state["pipeline"].append({
            "step":       len(state["pipeline"]) + 1,
            "skill_name": skill_name,
            "status":     "in_progress",
        })
        self.save(state)
        return state

    def complete_skill(self, state: dict, outputs: dict) -> dict:
        """Mark the current skill as completed and move it to skills_executed."""
        if not state.get("current_skill"):
            return state

        skill_record = state["current_skill"]
        skill_record["status"]       = "completed"
        skill_record["outputs"]      = outputs
        skill_record["completed_at"] = _now_iso()

        state["skills_executed"].append(skill_record)

        # Update pipeline entry
        for entry in state["pipeline"]:
            if entry["skill_name"] == skill_record["skill_name"] and entry["status"] == "in_progress":
                entry["status"] = "completed"
                break

        state["current_skill"] = None
        self.save(state)
        return state

    def fail_skill(self, state: dict, error: str, retry: bool = False) -> dict:
        """Mark the current skill as failed."""
        if not state.get("current_skill"):
            return state

        if retry:
            state["current_skill"]["retries"] += 1
            state["current_skill"]["status"]   = "retrying"
        else:
            state["current_skill"]["status"] = "failed"
            state["current_skill"]["error"]  = error

            for entry in state["pipeline"]:
                if entry["skill_name"] == state["current_skill"]["skill_name"]:
                    entry["status"] = "failed"
                    break

        self.save(state)
        return state

    def pause_skill(self, state: dict) -> dict:
        """Pause the current skill (user changed direction)."""
        if state.get("current_skill"):
            state["current_skill"]["status"] = "paused"
            for entry in state["pipeline"]:
                if entry["skill_name"] == state["current_skill"]["skill_name"]:
                    entry["status"] = "paused"
                    break
        self.save(state)
        return state

    def resume_skill(self, state: dict) -> dict:
        """Resume a paused skill."""
        if state.get("current_skill") and state["current_skill"]["status"] == "paused":
            state["current_skill"]["status"] = "in_progress"
            for entry in state["pipeline"]:
                if entry["skill_name"] == state["current_skill"]["skill_name"]:
                    entry["status"] = "in_progress"
                    break
        self.save(state)
        return state

    def update_context(self, state: dict, key: str, value) -> dict:
        """Add or update a key in the workflow context."""
        state["context"][key] = value
        self.save(state)
        return state

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def get_all_outputs(self, state: dict) -> dict:
        """
        Collect all outputs from all completed skills.
        Returns a flat dict: {skill_name: {output_key: value, ...}, ...}
        """
        outputs = {}
        for skill in state.get("skills_executed", []):
            if skill.get("outputs"):
                outputs[skill["skill_name"]] = skill["outputs"]
        return outputs

    def get_pipeline_summary(self, state: dict) -> str:
        """Return a text table of the current pipeline."""
        pipeline = state.get("pipeline", [])
        if not pipeline:
            return "No skills executed yet."

        lines = [
            f"\nCurrent Pipeline: {state['project_name']}",
            f"+---------+{'':->30}+{'':->12}+",
            f"| {'Step':<7} | {'Skill':<28} | {'Status':<10} |",
            f"+---------+{'':->30}+{'':->12}+",
        ]
        for entry in pipeline:
            status_icon = {
                "completed":   "✓",
                "in_progress": "▶",
                "paused":      "⏸",
                "failed":      "✗",
                "retrying":    "↻",
            }.get(entry["status"], " ")
            lines.append(
                f"| {entry['step']:<7} | {entry['skill_name']:<28} | {status_icon} {entry['status']:<8} |"
            )
        lines.append(f"+---------+{'':->30}+{'':->12}+\n")
        return "\n".join(lines)

    def get_last_skill(self, state: dict) -> Optional[dict]:
        """Return the most recently completed skill."""
        executed = state.get("skills_executed", [])
        return executed[-1] if executed else None
