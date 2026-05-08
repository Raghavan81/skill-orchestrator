"""
core.py
-------
Main orchestrator loop.
Ties together: SkillDetector, StateManager, InputResolver,
OutputMatcher, and SkillExecutor into one interactive workflow engine.
"""

from pathlib import Path
from typing import Callable, Optional

from .skill_detector import SkillDetector
from .state_manager  import StateManager
from .input_resolver import InputResolver
from .output_matcher import OutputMatcher
from .skill_executor import SkillExecutor


class SkillOrchestrator:
    """
    Main orchestrator class.
    Runs an interactive workflow: ask → discover → execute → repeat.
    """

    def __init__(
        self,
        workspace: Path,
        ask_fn: Callable[[str], str] = input,
        print_fn: Callable[[str], None] = print,
    ):
        """
        workspace: Path to the user's working directory
        ask_fn:    Callable to ask the user a question (returns their answer)
        print_fn:  Callable to display output to the user
        """
        self.workspace  = Path(workspace)
        self.ask_fn     = ask_fn
        self.print_fn   = print_fn

        self.detector  = SkillDetector(self.workspace)
        self.matcher   = OutputMatcher()
        self.executor  = SkillExecutor(ask_fn=ask_fn, print_fn=print_fn)
        self.resolver  = InputResolver(ask_fn=ask_fn)

        self.state:   Optional[dict] = None
        self.manager: Optional[StateManager] = None

    # ------------------------------------------------------------------
    # Entry Point
    # ------------------------------------------------------------------

    def run(self) -> None:
        """Start the orchestrator interactive loop."""
        self.print_fn("\n  Skill Orchestrator  ")
        self.print_fn("=" * 40)

        # Step 1: Ask for project name
        project_name = self.ask_fn("What is your project name? ").strip()
        if not project_name:
            self.print_fn("Project name cannot be empty. Exiting.")
            return

        self.manager = StateManager(self.workspace, project_name)

        # Step 2: Check for existing workflow
        if self.manager.exists():
            self.state = self.manager.load()
            last_skill = self.manager.get_last_skill(self.state)
            last_info  = f" (last skill: {last_skill['skill_name']})" if last_skill else ""
            resume     = self.ask_fn(
                f"\nFound existing workflow for \"{project_name}\"{last_info}.\n"
                f"Resume this workflow? (yes/no) "
            ).strip().lower()

            if resume not in ("yes", "y"):
                # Start fresh
                goal       = self.ask_fn("\nWhat would you like to do? ").strip()
                env        = self.detector.detect_environment()
                self.state = self.manager.create(goal, env)
        else:
            # Step 3: Start new workflow
            goal       = self.ask_fn(f"\nStarting new workflow for \"{project_name}\".\nWhat would you like to do? ").strip()
            env        = self.detector.detect_environment()
            self.state = self.manager.create(goal, env)

        # Main loop
        self._main_loop()

    # ------------------------------------------------------------------
    # Main Loop
    # ------------------------------------------------------------------

    def _main_loop(self) -> None:
        """
        Core interactive loop:
        1. Get user direction
        2. Search skills
        3. User picks skill
        4. Resolve inputs
        5. Execute skill
        6. Save state
        7. Repeat
        """
        while True:
            # If resuming a paused skill, offer to continue it
            if self.state.get("current_skill") and self.state["current_skill"]["status"] == "paused":
                paused_skill_name = self.state["current_skill"]["skill_name"]
                self.print_fn(self.manager.get_pipeline_summary(self.state))
                choice = self.ask_fn(
                    f"\nYou have a paused skill: {paused_skill_name}.\n"
                    f"Resume it or continue with new direction? (resume/new) "
                ).strip().lower()

                if choice in ("resume", "r"):
                    self.state = self.manager.resume_skill(self.state)
                    self._execute_current_skill()
                    continue

            # Get user direction
            direction = self.ask_fn("\nWhat would you like to do next? (or 'done' to finish) ").strip()

            if direction.lower() in ("done", "exit", "quit", "stop"):
                self._finish()
                break

            # Search for matching skills
            self._discover_and_execute(direction)

    # ------------------------------------------------------------------
    # Skill Discovery & Execution
    # ------------------------------------------------------------------

    def _discover_and_execute(self, direction: str) -> None:
        """Search for skills, let user pick, resolve inputs, execute."""

        # Search skills by keywords
        matches = self.detector.search_skills(direction, top_n=3)

        if not matches:
            self.print_fn(f"\nNo skills found matching \"{direction}\".")
            self.print_fn("Try different keywords or check your skill registry.")
            return

        # Show top 3 options
        self.print_fn(f"\nHere are the top {len(matches)} skills for \"{direction}\":\n")
        for i, skill in enumerate(matches, 1):
            self.print_fn(f"  {i}. {skill['name']}")
            self.print_fn(f"     {skill['description']}\n")

        # User picks skill
        while True:
            choice = self.ask_fn(f"Which skill would you like to use? (1-{len(matches)}) ").strip()
            if choice.isdigit() and 1 <= int(choice) <= len(matches):
                chosen_skill = matches[int(choice) - 1]
                break
            self.print_fn(f"Please enter a number between 1 and {len(matches)}.")

        # Check if user wants to change direction mid-skill
        if self.state.get("current_skill") and self.state["current_skill"]["status"] == "in_progress":
            self.print_fn(self.manager.get_pipeline_summary(self.state))
            mid_choice = self.ask_fn(
                f"\nYou are currently running: {self.state['current_skill']['skill_name']}.\n"
                f"Finish the current skill first, or pause and move on? (finish/pause) "
            ).strip().lower()

            if mid_choice in ("finish", "f"):
                self._execute_current_skill()
            else:
                self.state = self.manager.pause_skill(self.state)

        # Recommend outputs from previous skills
        all_outputs   = self.manager.get_all_outputs(self.state)
        recommended   = self.matcher.recommend(all_outputs, chosen_skill)
        use_recommended = False

        if recommended:
            self.print_fn("\n" + self.matcher.format_recommendation(recommended))
            confirm = self.ask_fn("").strip().lower()
            use_recommended = confirm in ("yes", "y")

        # Resolve inputs (one question at a time)
        inputs = self.resolver.resolve(
            skill=chosen_skill,
            recommended_outputs=recommended,
            confirmed=use_recommended,
        )

        # Start skill in state
        self.state = self.manager.start_skill(self.state, chosen_skill["name"], inputs)

        # Execute skill
        try:
            outputs = self.executor.execute(chosen_skill, inputs, self.state)
            self.state = self.manager.complete_skill(self.state, outputs)
        except Exception as e:
            self.state = self.manager.fail_skill(self.state, str(e))
            self.print_fn(f"\n  Error: {e}")

        # Show pipeline summary after each skill
        self.print_fn(self.manager.get_pipeline_summary(self.state))

    def _execute_current_skill(self) -> None:
        """Execute the currently active (paused/in-progress) skill."""
        current = self.state.get("current_skill")
        if not current:
            return

        skill_name = current["skill_name"]
        inputs     = current.get("inputs", {})

        # Find skill metadata from registry
        registry = self.detector.get_registry()
        skill    = next((s for s in registry if s["name"] == skill_name), None)

        if not skill:
            self.print_fn(f"\nCould not find skill '{skill_name}' in registry.")
            return

        try:
            outputs    = self.executor.execute(skill, inputs, self.state)
            self.state = self.manager.complete_skill(self.state, outputs)
        except Exception as e:
            self.state = self.manager.fail_skill(self.state, str(e))
            self.print_fn(f"\n  Error: {e}")

        self.print_fn(self.manager.get_pipeline_summary(self.state))

    # ------------------------------------------------------------------
    # Finish
    # ------------------------------------------------------------------

    def _finish(self) -> None:
        """Wrap up the workflow and show a final summary."""
        self.state["current_phase"] = "completed"
        self.manager.save(self.state)

        self.print_fn("\n" + "=" * 40)
        self.print_fn(f"Workflow \"{self.state['project_name']}\" complete.")
        self.print_fn(self.manager.get_pipeline_summary(self.state))
        self.print_fn(f"State saved to: {self.manager.state_path}")
        self.print_fn("=" * 40 + "\n")
