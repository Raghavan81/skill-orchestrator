"""
input_resolver.py
-----------------
Resolves inputs for a skill by:
1. Checking prior skill outputs (via output_matcher)
2. Asking the user one question at a time for any missing inputs
"""

from pathlib import Path
from typing import Callable, Optional


class InputResolver:
    """
    Resolves skill inputs by combining prior outputs with user-provided values.
    Asks the user ONE question at a time for any missing required inputs.
    """

    def __init__(self, ask_fn: Callable[[str], str]):
        """
        ask_fn: A callable that takes a question string and returns the user's answer.
                In CLI mode this is input(). In Hermes mode this is clarify().
        """
        self.ask_fn = ask_fn

    def resolve(
        self,
        skill: dict,
        recommended_outputs: dict,
        confirmed: bool,
    ) -> dict:
        """
        Resolve all inputs for a skill.

        Args:
            skill:                The skill metadata dict (from SkillDetector)
            recommended_outputs:  Dict of {input_name: value} recommended by OutputMatcher
            confirmed:            Whether the user confirmed using recommended outputs

        Returns:
            A dict of resolved {input_name: value} pairs
        """
        resolved = {}

        # Start with confirmed recommended outputs
        if confirmed and recommended_outputs:
            resolved.update(recommended_outputs)

        # Parse required inputs from skill content (look for ## Inputs section)
        required_inputs = self._parse_required_inputs(skill)

        # Ask user for any missing required inputs, one at a time
        for input_name, input_meta in required_inputs.items():
            if input_name in resolved:
                continue  # Already resolved from prior outputs

            if input_meta.get("required", True):
                answer = self._ask_for_input(input_name, input_meta)
                resolved[input_name] = answer
            elif input_meta.get("default") is not None:
                resolved[input_name] = input_meta["default"]

        return resolved

    def _ask_for_input(self, input_name: str, input_meta: dict) -> str:
        """Ask the user for a single input value."""
        label       = input_meta.get("label", input_name.replace("_", " ").title())
        description = input_meta.get("description", "")
        default     = input_meta.get("default")

        if description:
            question = f"{label} ({description})"
        else:
            question = label

        if default is not None:
            question += f" [default: {default}]"

        question += ": "

        answer = self.ask_fn(question)

        # Use default if user provides empty answer
        if not answer and default is not None:
            return str(default)

        return answer

    def _parse_required_inputs(self, skill: dict) -> dict:
        """
        Parse required inputs from skill SKILL.md content.
        Looks for a YAML block or ## Inputs section.
        Returns a dict: {input_name: {required, default, description, label}}
        """
        content = skill.get("content", "")
        inputs  = {}

        # Try to find an ## Inputs section in the SKILL.md
        lines = content.splitlines()
        in_inputs_section = False

        for line in lines:
            stripped = line.strip()

            if stripped.lower() in ("## inputs", "### inputs", "# inputs"):
                in_inputs_section = True
                continue

            if in_inputs_section:
                # Stop at next section header
                if stripped.startswith("#"):
                    break

                # Parse lines like: - `input_name` (required): description
                if stripped.startswith("-") and "`" in stripped:
                    try:
                        name_part = stripped.split("`")[1]
                        required  = "required" in stripped.lower()
                        desc_part = stripped.split(":")[-1].strip() if ":" in stripped else ""
                        inputs[name_part] = {
                            "required":    required,
                            "default":     None,
                            "description": desc_part,
                            "label":       name_part.replace("_", " ").title(),
                        }
                    except (IndexError, ValueError):
                        continue

        return inputs
