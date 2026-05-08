"""
Skill Orchestrator Package
--------------------------
A platform-agnostic skill orchestrator that chains skills together
as an interactive workflow.
"""

from .core import SkillOrchestrator
from .skill_detector import SkillDetector
from .state_manager import StateManager
from .skill_executor import SkillExecutor
from .input_resolver import InputResolver
from .output_matcher import OutputMatcher

__version__ = "1.0.0"
__all__ = [
    "SkillOrchestrator",
    "SkillDetector",
    "StateManager",
    "SkillExecutor",
    "InputResolver",
    "OutputMatcher",
]
