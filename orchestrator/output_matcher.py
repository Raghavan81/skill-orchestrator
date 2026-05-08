"""
output_matcher.py
-----------------
Uses an LLM to semantically match outputs from previous skills
to inputs needed by the next skill.
Recommends relevant outputs and asks the user to confirm.
"""

import json
import os
from typing import Optional


# Simple LLM client — uses the same provider as the host environment
# (Hermes, Cursor, Databricks, etc.)
def _call_llm(prompt: str) -> str:
    """
    Call the LLM to match outputs to inputs.
    Falls back to a simple keyword match if no LLM is available.
    """
    # Try OpenAI-compatible endpoint (works for Hermes, Cursor, Databricks)
    try:
        import openai
        api_key  = os.environ.get("OPENAI_API_KEY") or os.environ.get("DATABRICKS_TOKEN")
        base_url = os.environ.get("OPENAI_BASE_URL") or os.environ.get("DATABRICKS_HOST")

        client = openai.OpenAI(api_key=api_key, base_url=base_url)
        response = client.chat.completions.create(
            model=os.environ.get("ORCHESTRATOR_LLM_MODEL", "gpt-4o-mini"),
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
            max_tokens=512,
        )
        return response.choices[0].message.content.strip()
    except Exception:
        return ""


class OutputMatcher:
    """
    Matches outputs from previous skills to inputs needed by the next skill.
    Uses LLM for semantic relevance matching.
    """

    def recommend(
        self,
        previous_outputs: dict,
        next_skill: dict,
    ) -> dict:
        """
        Recommend which previous outputs are relevant for the next skill.

        Args:
            previous_outputs: {skill_name: {output_key: value, ...}, ...}
            next_skill:       The next skill metadata dict

        Returns:
            A dict of recommended {input_name: value} pairs
        """
        if not previous_outputs:
            return {}

        # Flatten all previous outputs into a single list
        flat_outputs = []
        for skill_name, outputs in previous_outputs.items():
            if isinstance(outputs, dict):
                for key, value in outputs.items():
                    flat_outputs.append({
                        "from_skill": skill_name,
                        "key":        key,
                        "value":      str(value)[:200],  # Truncate long values
                    })

        if not flat_outputs:
            return {}

        # Build LLM prompt
        prompt = self._build_prompt(flat_outputs, next_skill)
        llm_response = _call_llm(prompt)

        if llm_response:
            return self._parse_llm_response(llm_response, flat_outputs)

        # Fallback: simple keyword matching
        return self._keyword_match(flat_outputs, next_skill)

    def format_recommendation(self, recommended: dict) -> str:
        """
        Format the recommendation as a human-readable string.
        """
        if not recommended:
            return ""

        lines = ["I recommend using these outputs from previous skills:"]
        for input_name, value in recommended.items():
            lines.append(f"  - {input_name}: {str(value)[:100]}")
        lines.append("\nUse these as inputs? (yes/no)")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Private Helpers
    # ------------------------------------------------------------------

    def _build_prompt(self, flat_outputs: list, next_skill: dict) -> str:
        outputs_json = json.dumps(flat_outputs, indent=2)
        skill_name   = next_skill.get("name", "")
        skill_desc   = next_skill.get("description", "")

        return f"""You are helping an orchestrator match outputs from previous skills to inputs for the next skill.

Next skill to run:
  Name: {skill_name}
  Description: {skill_desc}

Available outputs from previous skills:
{outputs_json}

Which of these outputs are most relevant as inputs for the next skill?
Return a JSON object mapping input_name -> value for the most relevant matches only.
If nothing is relevant, return an empty object {{}}.
Return ONLY valid JSON, no explanation."""

    def _parse_llm_response(self, response: str, flat_outputs: list) -> dict:
        """Parse the LLM's JSON response into a dict."""
        try:
            # Strip markdown code fences if present
            response = response.strip()
            if response.startswith("```"):
                response = response.split("```")[1]
                if response.startswith("json"):
                    response = response[4:]
            return json.loads(response.strip())
        except Exception:
            return {}

    def _keyword_match(self, flat_outputs: list, next_skill: dict) -> dict:
        """
        Fallback: match outputs to inputs by keyword overlap.
        """
        skill_words = set(
            next_skill.get("name", "").lower().replace("-", " ").split()
            + next_skill.get("description", "").lower().split()
            + [t.lower() for t in next_skill.get("tags", [])]
        )

        matched = {}
        for output in flat_outputs:
            key_words = set(output["key"].lower().replace("_", " ").split())
            if key_words & skill_words:
                matched[output["key"]] = output["value"]

        return matched
