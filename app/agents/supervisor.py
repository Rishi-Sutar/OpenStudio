"""
Supervisor Agent Module (Deterministic Stage Router)
"""
import logging
from typing import Dict, Any

from app.agents.base import BaseAgent
from app.models.project import VideoProjectState, ProjectStage

logger = logging.getLogger(__name__)

class SupervisorAgent(BaseAgent):
    """
    Supervisor Agent coordinating workflow routing deterministically.
    Does NOT invoke LLM generation.
    Routing order: INIT → RESEARCH → PLANNING → SCRIPT → STORYBOARD → COMPLETED
    """
    def __init__(self):
        super().__init__(name="SupervisorAgent", stage=ProjectStage.INIT)

    def determine_next_stage(self, state: VideoProjectState) -> ProjectStage:
        """
        Deterministic routing logic evaluating state completion.
        Routing order: RESEARCH → PLANNING → SCRIPT → STORYBOARD → COMPLETED
        """
        if state.current_stage == ProjectStage.FAILED:
            return ProjectStage.FAILED

        if state.research is None:
            return ProjectStage.RESEARCH

        if state.plan is None:
            return ProjectStage.PLANNING

        if state.script is None:
            return ProjectStage.SCRIPT

        if state.storyboard is None:
            return ProjectStage.STORYBOARD

        return ProjectStage.COMPLETED

    def _run_stage(self, state: VideoProjectState, is_testing: bool = False, **kwargs: Any) -> Dict[str, Any]:
        next_stage = self.determine_next_stage(state)
        logger.info(f"[SupervisorAgent] Evaluated state. Current: '{state.current_stage}', Next: '{next_stage}'")
        return {"current_stage": next_stage}
