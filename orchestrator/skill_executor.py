"""
skill_executor.py
-----------------
Executes a skill by loading its SKILL.md content and passing it
to the host environment's AI agent as a system prompt + task.
Handles retry logic: auto-retry once, then ask user on second failure.
"""

import subprocess
import sys
from pathlib import Path
from typing import Callable, Optional


class SkillExecutionError(Exception):
    pass


class SkillExecutor:
    """
    Executes a skill in the current environment.
    Supports retry: auto-retries once on failure, then asks user.
    """

    MAX_AUTO_RETRIES = 1

    def __init__(
        self,
        ask_fn: Callable[[str], str],
        print_fn: Callable[[str], None] = print,
    ):
        """
        ask_fn:  Callable to ask the user a question (returns their answer)
        print_fn: Callable to display output to the user
        """
        self.ask_fn   = ask_fn
        self.print_fn = print_fn

    def execute(
        self,
        skill: dict,
        inputs: dict,
        state: dict,
    ) -> dict:
        """
        Execute a skill with the given inputs.

        Args:
            skill:  Skill metadata dict (from SkillDetector)
            inputs: Resolved input dict (from InputResolver)
            state:  Current workflow state (for context)

        Returns:
            A dict of skill outputs: {output_key: value, ...}
        """
        skill_name = skill["name"]
        retries    = 0

        while True:
            self.print_fn(f"\nRunning {skill_name}...")

            try:
                outputs = self._run_skill(skill, inputs, state)
                self.print_fn(f"\n✓ {skill_name} complete.")
                self._print_outputs(outputs)
                return outputs

            except SkillExecutionError as e:
                retries += 1

                if retries <= self.MAX_AUTO_RETRIES:
                    self.print_fn(f"\n  {skill_name} failed. Retrying... ({retries}/{self.MAX_AUTO_RETRIES})")
                    continue

                # Second failure: ask user what to do
                self.print_fn(f"\n  {skill_name} failed twice.")
                user_response = self.ask_fn("What would you like to do?")
                return self._handle_failure_response(user_response, skill, inputs, state)

    def _run_skill(self, skill: dict, inputs: dict, state: dict) -> dict:
        """
        Run the skill. Dispatches to the appropriate execution method
        based on the environment.

        In Hermes/Cursor/Copilot: the skill content is injected as context
        and the AI agent executes it.

        In CLI mode: the skill is run as a subprocess with JSON I/O.
        """
        skill_path = Path(skill["path"])
        skill_content = skill.get("content", "")

        # Build execution context
        context = {
            "skill_name":     skill["name"],
            "skill_path":     str(skill_path),
            "inputs":         inputs,
            "workflow_state": {
                "project_name":    state.get("project_name"),
                "user_goal":       state.get("user_goal"),
                "skills_executed": [s["skill_name"] for s in state.get("skills_executed", [])],
            },
        }

        # Check for a runnable script in the skill directory
        skill_dir    = skill_path.parent
        run_script   = skill_dir / "run.py"
        run_script_sh = skill_dir / "run.sh"

        if run_script.exists():
            return self._run_python_script(run_script, context)
        elif run_script_sh.exists():
            return self._run_shell_script(run_script_sh, context)
        else:
            # No runnable script: return skill content as output
            # (the AI agent in the host IDE will execute it)
            return {
                "skill_content": skill_content,
                "inputs":        inputs,
                "status":        "ready_for_agent",
                "message":       f"Skill {skill['name']} loaded. Pass inputs to the AI agent.",
            }

    def _run_python_script(self, script_path: Path, context: dict) -> dict:
        """Run a skill's run.py script with JSON context via stdin."""
        import json
        try:
            result = subprocess.run(
                [sys.executable, str(script_path)],
                input=json.dumps(context),
                capture_output=True,
                text=True,
                timeout=300,
            )
            if result.returncode != 0:
                raise SkillExecutionError(result.stderr or "Script failed")
            return json.loads(result.stdout) if result.stdout.strip() else {"status": "completed"}
        except subprocess.TimeoutExpired:
            raise SkillExecutionError("Skill execution timed out (300s)")
        except json.JSONDecodeError:
            return {"status": "completed", "raw_output": result.stdout}

    def _run_shell_script(self, script_path: Path, context: dict) -> dict:
        """Run a skill's run.sh script."""
        import json
        try:
            result = subprocess.run(
                ["bash", str(script_path)],
                input=json.dumps(context),
                capture_output=True,
                text=True,
                timeout=300,
            )
            if result.returncode != 0:
                raise SkillExecutionError(result.stderr or "Script failed")
            return {"status": "completed", "raw_output": result.stdout}
        except subprocess.TimeoutExpired:
            raise SkillExecutionError("Skill execution timed out (300s)")

    def _handle_failure_response(
        self,
        user_response: str,
        skill: dict,
        inputs: dict,
        state: dict,
    ) -> dict:
        """Handle user's open-ended response to a double failure."""
        response_lower = user_response.lower()

        if any(w in response_lower for w in ["retry", "try again", "again"]):
            return self.execute(skill, inputs, state)
        elif any(w in response_lower for w in ["skip", "next", "move on"]):
            return {"status": "skipped", "reason": user_response}
        elif any(w in response_lower for w in ["abort", "stop", "cancel", "quit"]):
            return {"status": "aborted", "reason": user_response}
        else:
            # Treat as instruction — return as context for the next step
            return {"status": "user_redirected", "instruction": user_response}

    def _print_outputs(self, outputs: dict) -> None:
        """Print key outputs to the user."""
        if not outputs:
            return
        skip_keys = {"skill_content", "status", "ready_for_agent"}
        shown = {k: v for k, v in outputs.items() if k not in skip_keys}
        if shown:
            self.print_fn("  Outputs:")
            for key, value in shown.items():
                self.print_fn(f"    {key}: {str(value)[:120]}")
