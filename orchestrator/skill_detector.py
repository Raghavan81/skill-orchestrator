"""
skill_detector.py
-----------------
Detects the current environment (Hermes, Cursor, Databricks, etc.)
and scans for available SKILL.md files in the appropriate directories.
Caches the skill registry with a TTL to avoid repeated filesystem scans.
"""

import os
import json
import time
import yaml
import hashlib
from pathlib import Path
from typing import Optional


# Environment-specific skill directories
SKILL_DIRS = {
    "hermes":     [Path.home() / ".hermes" / "skills"],
    "cursor":     [Path.home() / ".cursor" / "skills"],
    "copilot":    [Path.home() / ".agents" / "skills"],
    "databricks": [Path("/Workspace/skills"), Path("/dbfs/skills")],
    "generic":    [Path.home() / ".agents" / "skills"],
}

CACHE_TTL_SECONDS = 3600  # 1 hour


class SkillDetector:
    """
    Detects the current environment and scans for available SKILL.md files.
    Caches results with a TTL.
    """

    def __init__(self, workspace: Path, cache_ttl: int = CACHE_TTL_SECONDS):
        self.workspace = workspace
        self.cache_ttl = cache_ttl
        self.cache_path = workspace / ".orchestrator" / ".skill-registry-cache.json"
        self._registry: list[dict] = []

    # ------------------------------------------------------------------
    # Environment Detection
    # ------------------------------------------------------------------

    def detect_environment(self) -> str:
        """
        Detect the current runtime environment.
        Returns one of: hermes, cursor, copilot, databricks, generic
        """
        # Databricks: DATABRICKS_RUNTIME_VERSION is set in all Databricks clusters
        if os.environ.get("DATABRICKS_RUNTIME_VERSION"):
            return "databricks"

        # Cursor: CURSOR_SESSION_ID or CURSOR_TRACE_ID is set
        if os.environ.get("CURSOR_SESSION_ID") or os.environ.get("CURSOR_TRACE_ID"):
            return "cursor"

        # GitHub Copilot: GITHUB_COPILOT_TOKEN or COPILOT_GITHUB_TOKEN is set
        if os.environ.get("GITHUB_COPILOT_TOKEN") or os.environ.get("COPILOT_GITHUB_TOKEN"):
            return "copilot"

        # Hermes: HERMES_HOME or ~/.hermes exists
        hermes_home = os.environ.get("HERMES_HOME", str(Path.home() / ".hermes"))
        if Path(hermes_home).exists():
            return "hermes"

        return "generic"

    # ------------------------------------------------------------------
    # Skill Scanning
    # ------------------------------------------------------------------

    def scan_skills(self, environment: Optional[str] = None) -> list[dict]:
        """
        Scan for SKILL.md files in the appropriate directories for the environment.
        Returns a list of skill metadata dicts.
        """
        env = environment or self.detect_environment()
        dirs = SKILL_DIRS.get(env, SKILL_DIRS["generic"])

        # Also scan workspace-local skills
        local_skills_dir = self.workspace / "skills"
        if local_skills_dir.exists():
            dirs = list(dirs) + [local_skills_dir]

        skills = []
        for skill_dir in dirs:
            if not skill_dir.exists():
                continue
            for skill_md in skill_dir.rglob("SKILL.md"):
                metadata = self._parse_skill_metadata(skill_md)
                if metadata:
                    skills.append(metadata)

        return skills

    def _parse_skill_metadata(self, skill_path: Path) -> Optional[dict]:
        """
        Parse YAML frontmatter from a SKILL.md file.
        Returns a dict with name, description, tags, path.
        """
        try:
            content = skill_path.read_text(encoding="utf-8")
            if not content.startswith("---"):
                return None

            # Extract YAML frontmatter between --- delimiters
            end = content.find("---", 3)
            if end == -1:
                return None

            frontmatter = content[3:end].strip()
            metadata = yaml.safe_load(frontmatter)

            if not metadata or not isinstance(metadata, dict):
                return None

            return {
                "name":        metadata.get("name", skill_path.parent.name),
                "description": metadata.get("description", ""),
                "tags":        metadata.get("tags", []),
                "triggers":    metadata.get("triggers", []),
                "path":        str(skill_path),
                "content":     content,
            }
        except Exception:
            return None

    # ------------------------------------------------------------------
    # Keyword Search
    # ------------------------------------------------------------------

    def search_skills(self, query: str, top_n: int = 3) -> list[dict]:
        """
        Search skills by keyword matching against name, description, and tags.
        Returns top N most relevant skills.
        """
        registry = self.get_registry()
        if not registry:
            return []

        query_words = set(query.lower().split())
        scored = []

        for skill in registry:
            score = 0
            name_words        = set(skill["name"].lower().replace("-", " ").split())
            description_words = set(skill["description"].lower().split())
            tag_words         = set(t.lower() for t in skill.get("tags", []))
            trigger_words     = set(
                w for t in skill.get("triggers", []) for w in t.lower().split()
            )

            # Score: name match = 3pts, tag match = 2pts, description match = 1pt, trigger = 2pts
            score += len(query_words & name_words)        * 3
            score += len(query_words & tag_words)         * 2
            score += len(query_words & trigger_words)     * 2
            score += len(query_words & description_words) * 1

            if score > 0:
                scored.append((score, skill))

        # Sort by score descending, return top N
        scored.sort(key=lambda x: x[0], reverse=True)
        return [skill for _, skill in scored[:top_n]]

    # ------------------------------------------------------------------
    # Cache Management
    # ------------------------------------------------------------------

    def get_registry(self, force_refresh: bool = False) -> list[dict]:
        """
        Get the skill registry. Uses cache if valid, otherwise scans fresh.
        """
        if not force_refresh and self._is_cache_valid():
            return self._load_cache()

        environment = self.detect_environment()
        skills = self.scan_skills(environment)
        self._save_cache(environment, skills)
        self._registry = skills
        return skills

    def _is_cache_valid(self) -> bool:
        """Check if the cache file exists and is within TTL."""
        if not self.cache_path.exists():
            return False
        try:
            cache = json.loads(self.cache_path.read_text())
            detected_at = cache.get("detected_at", 0)
            return (time.time() - detected_at) < self.cache_ttl
        except Exception:
            return False

    def _load_cache(self) -> list[dict]:
        """Load skill registry from cache file."""
        try:
            cache = json.loads(self.cache_path.read_text())
            return cache.get("skills", [])
        except Exception:
            return []

    def _save_cache(self, environment: str, skills: list[dict]) -> None:
        """Save skill registry to cache file."""
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache = {
            "environment":   environment,
            "detected_at":   time.time(),
            "cache_ttl_seconds": self.cache_ttl,
            "skills":        skills,
        }
        self.cache_path.write_text(json.dumps(cache, indent=2))
