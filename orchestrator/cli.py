"""
cli.py
------
CLI entry point for the skill orchestrator.
Supports two modes:
  1. Interactive mode: python cli.py --workspace /path/to/workspace
  2. JSON mode:        python cli.py --input input.json --output output.json
"""

import argparse
import json
import sys
from pathlib import Path

# Allow running as a script directly
sys.path.insert(0, str(Path(__file__).parent.parent))

from orchestrator.core import SkillOrchestrator


def run_interactive(workspace: Path) -> None:
    """Run the orchestrator in interactive mode."""
    orchestrator = SkillOrchestrator(workspace=workspace)
    orchestrator.run()


def run_json_mode(input_path: Path, output_path: Path) -> None:
    """
    Run the orchestrator in JSON mode (language-agnostic interface).

    Input JSON schema:
    {
      "project_name": "my-project",
      "action": "start" | "resume" | "execute_skill" | "get_state" | "finish",
      "payload": {
        "user_goal":    "...",       # for action=start
        "direction":    "...",       # for action=execute_skill
        "skill_choice": 1,           # for action=execute_skill (1-3)
        "inputs":       {...},       # for action=execute_skill
        "use_recommended": true      # for action=execute_skill
      }
    }

    Output JSON schema:
    {
      "status": "ok" | "error",
      "action_taken": "...",
      "state": {...},
      "options": [...],              # skill options to show user
      "question": "...",             # next question to ask user
      "message": "...",              # message to display
      "pipeline_summary": "..."      # current pipeline table
    }
    """
    try:
        input_data = json.loads(input_path.read_text(encoding="utf-8"))
    except Exception as e:
        _write_output(output_path, {"status": "error", "message": f"Failed to read input: {e}"})
        return

    project_name = input_data.get("project_name", "")
    action       = input_data.get("action", "")
    payload      = input_data.get("payload", {})
    workspace    = Path(input_data.get("workspace", "."))

    if not project_name:
        _write_output(output_path, {"status": "error", "message": "project_name is required"})
        return

    from orchestrator.skill_detector import SkillDetector
    from orchestrator.state_manager  import StateManager
    from orchestrator.output_matcher import OutputMatcher
    from orchestrator.input_resolver import InputResolver

    detector = SkillDetector(workspace)
    manager  = StateManager(workspace, project_name)
    matcher  = OutputMatcher()

    # --- ACTION: start ---
    if action == "start":
        goal  = payload.get("user_goal", "")
        env   = detector.detect_environment()
        state = manager.create(goal, env)
        _write_output(output_path, {
            "status":       "ok",
            "action_taken": "workflow_started",
            "state":        state,
            "question":     "What would you like to do?",
        })

    # --- ACTION: resume ---
    elif action == "resume":
        if manager.exists():
            state      = manager.load()
            last_skill = manager.get_last_skill(state)
            _write_output(output_path, {
                "status":           "ok",
                "action_taken":     "workflow_resumed",
                "state":            state,
                "pipeline_summary": manager.get_pipeline_summary(state),
                "question":         "What would you like to do next?",
            })
        else:
            _write_output(output_path, {
                "status":  "error",
                "message": f"No existing workflow found for project '{project_name}'",
            })

    # --- ACTION: search_skills ---
    elif action == "search_skills":
        direction = payload.get("direction", "")
        matches   = detector.search_skills(direction, top_n=3)
        options   = [{"index": i + 1, "name": s["name"], "description": s["description"]}
                     for i, s in enumerate(matches)]
        _write_output(output_path, {
            "status":       "ok",
            "action_taken": "skills_searched",
            "options":      options,
            "question":     f"Which skill would you like to use? (1-{len(options)})",
        })

    # --- ACTION: recommend_outputs ---
    elif action == "recommend_outputs":
        state       = manager.load()
        all_outputs = manager.get_all_outputs(state)
        skill_name  = payload.get("skill_name", "")
        registry    = detector.get_registry()
        skill       = next((s for s in registry if s["name"] == skill_name), None)

        if skill:
            recommended = matcher.recommend(all_outputs, skill)
            _write_output(output_path, {
                "status":        "ok",
                "action_taken":  "outputs_recommended",
                "recommended":   recommended,
                "message":       matcher.format_recommendation(recommended),
            })
        else:
            _write_output(output_path, {"status": "error", "message": f"Skill '{skill_name}' not found"})

    # --- ACTION: get_state ---
    elif action == "get_state":
        state = manager.load()
        if state:
            _write_output(output_path, {
                "status":           "ok",
                "action_taken":     "state_loaded",
                "state":            state,
                "pipeline_summary": manager.get_pipeline_summary(state),
            })
        else:
            _write_output(output_path, {"status": "error", "message": "No state found"})

    # --- ACTION: finish ---
    elif action == "finish":
        state = manager.load()
        if state:
            state["current_phase"] = "completed"
            manager.save(state)
            _write_output(output_path, {
                "status":           "ok",
                "action_taken":     "workflow_finished",
                "state":            state,
                "pipeline_summary": manager.get_pipeline_summary(state),
                "message":          f"Workflow '{project_name}' complete. State saved to: {manager.state_path}",
            })
        else:
            _write_output(output_path, {"status": "error", "message": "No state found"})

    else:
        _write_output(output_path, {"status": "error", "message": f"Unknown action: {action}"})


def _write_output(output_path: Path, data: dict) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(
        description="Skill Orchestrator CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  Interactive mode:
    python cli.py --workspace /home/user/myproject

  JSON mode:
    python cli.py --input input.json --output output.json
        """,
    )
    parser.add_argument("--workspace", type=Path, default=Path("."),
                        help="Path to the workspace directory (default: current directory)")
    parser.add_argument("--input",  type=Path, help="Input JSON file (JSON mode)")
    parser.add_argument("--output", type=Path, help="Output JSON file (JSON mode)")

    args = parser.parse_args()

    if args.input and args.output:
        run_json_mode(args.input, args.output)
    else:
        run_interactive(args.workspace)


if __name__ == "__main__":
    main()
