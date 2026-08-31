"""
Planning Agent Module
Converts ResearchResult into a structured VideoPlan and computes deterministic scene word budgets.
"""
import logging
import math
from pathlib import Path
from typing import Dict, Any

from app.agents.base import BaseAgent
from app.models.project import VideoProjectState, ProjectStage
from app.models.planning import VideoPlan
from app.llm.factory import get_llm, invoke_structured

logger = logging.getLogger(__name__)


def compute_scene_word_budgets(plan: VideoPlan, wpm: int = 150) -> VideoPlan:
    """
    Calculates deterministic scene-level target word counts using the largest-remainder method.

    Formula:
        raw_words = (scene.estimated_duration / 60.0) * wpm
        total_target = round((plan.estimated_duration / 60.0) * wpm)

    Guarantees:
        sum(scene.target_word_count for scene in plan.scenes) == plan.target_word_count EXACTLY.

    Tie-breaker for identical remainders: scene_id ascending (deterministic).
    """
    if wpm <= 0:
        wpm = 150

    total_target = int(round((plan.estimated_duration / 60.0) * wpm))
    plan.target_word_count = total_target

    if not plan.scenes:
        return plan

    # 1. Raw floats and floored integer targets
    raw_words = [(scene.estimated_duration / 60.0) * wpm for scene in plan.scenes]
    floored_words = [int(math.floor(w)) for w in raw_words]
    remainders = [w - math.floor(w) for w in raw_words]

    # 2. Determine unallocated remainder words
    allocated = sum(floored_words)
    remaining = total_target - allocated

    # 3. Sort indices by (remainder DESC, scene_id ASC as tie breaker)
    indexed_remainders = [
        (remainders[i], -plan.scenes[i].scene_id, i)
        for i in range(len(plan.scenes))
    ]
    indexed_remainders.sort(reverse=True)

    # 4. Distribute 1 word to each of the top 'remaining' scenes
    final_targets = list(floored_words)
    for k in range(min(max(0, remaining), len(plan.scenes))):
        scene_idx = indexed_remainders[k][2]
        final_targets[scene_idx] += 1

    # 5. Assign to scenes
    for i, scene in enumerate(plan.scenes):
        scene.target_word_count = final_targets[i]

    # Verify exact invariant
    assert sum(s.target_word_count for s in plan.scenes) == plan.target_word_count, (
        f"Word budget sum invariant failed: sum({[s.target_word_count for s in plan.scenes]}) "
        f"!= {plan.target_word_count}"
    )

    return plan


class PlanningAgent(BaseAgent):
    """
    Planning Agent creating structured video production scene plan.
    """
    def __init__(self):
        super().__init__(name="PlanningAgent", stage=ProjectStage.PLANNING)
        prompt_path = Path(__file__).parent.parent / "prompts" / "planner.md"
        self.system_prompt = prompt_path.read_text(encoding="utf-8") if prompt_path.exists() else "Create a production plan."

    def _run_stage(self, state: VideoProjectState, is_testing: bool = False, **kwargs: Any) -> Dict[str, Any]:
        if not state.research:
            raise ValueError("Cannot execute PlanningAgent: state.research is missing")

        logger.info(f"[PlanningAgent] Creating production plan for topic: '{state.research.topic}'")

        research_summary = f"""
TOPIC: {state.research.topic}
SUMMARY: {state.research.summary}
KEY POINTS: {', '.join(state.research.key_points)}
VISUAL IDEAS: {', '.join(state.research.visual_ideas)}
"""

        prompt = f"""
{self.system_prompt}

USER REQUEST: {state.user_request}

RESEARCH SUMMARY:
{research_summary}

Task: Create a structured VideoPlan with clear scenes, estimated durations, purpose, visual goals, and narration goals.
"""

        llm = get_llm(state.project_config, is_testing=is_testing)
        plan: VideoPlan = invoke_structured(llm, prompt, VideoPlan)

        # Compute deterministic scene word budgets via largest-remainder method
        wpm = state.project_config.narration_words_per_minute
        plan = compute_scene_word_budgets(plan, wpm=wpm)

        logger.info(
            f"[PlanningAgent] Production plan created with {plan.scene_count} scenes "
            f"(Total Duration: {plan.estimated_duration}s, Target Words: {plan.target_word_count})"
        )
        return {"plan": plan}
