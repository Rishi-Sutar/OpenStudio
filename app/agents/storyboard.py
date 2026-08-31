"""
Storyboard Agent Module

Creates a structured visual blueprint (Storyboard) from the existing
ResearchResult, VideoPlan, and Script in the shared project state.

Responsibility:
    "What should the viewer see while the narration is happening?"

This agent does NOT:
    - search external sources
    - generate images, video, or audio
    - call any rendering tool
    - rewrite narration
    - invent factual claims

Deterministic validation (no LLM):
    1. Storyboard scenes must be non-empty
    2. All scene_ids must be unique
    3. Storyboard scene_id set must exactly equal Script scene_id set
    4. All scene.duration must be > 0
    5. All scene.visual_goal must be non-empty
    6. All scene.visual_type must be a valid VisualType enum member
    7. All asset.description must be non-empty

total_duration is always computed by Python code, never by the LLM.
"""
import logging
from pathlib import Path
from typing import Dict, Any

from app.agents.base import BaseAgent
from app.models.project import VideoProjectState, ProjectStage
from app.models.storyboard import Storyboard, VisualType, RendererHint
from app.llm.factory import get_llm, invoke_structured

logger = logging.getLogger(__name__)


class StoryboardAgent(BaseAgent):
    """
    Storyboard Agent — creates a visual production blueprint.
    Inherits all retry, logging, and error-handling from BaseAgent.
    """

    def __init__(self):
        super().__init__(name="StoryboardAgent", stage=ProjectStage.STORYBOARD)
        prompt_path = Path(__file__).parent.parent / "prompts" / "storyboard.md"
        self.system_prompt = (
            prompt_path.read_text(encoding="utf-8")
            if prompt_path.exists()
            else "You are a professional storyboard designer. Create a visual blueprint from the script."
        )

    # ------------------------------------------------------------------
    # Domain-specific execution (BaseAgent calls this via execute())
    # ------------------------------------------------------------------

    def _run_stage(self, state: VideoProjectState, is_testing: bool = False, **kwargs: Any) -> Dict[str, Any]:
        if not state.research:
            raise ValueError("StoryboardAgent requires research in state — research is missing.")
        if not state.plan:
            raise ValueError("StoryboardAgent requires plan in state — plan is missing.")
        if not state.script:
            raise ValueError("StoryboardAgent requires script in state — script is missing.")

        logger.info(
            f"[StoryboardAgent] Creating storyboard for {len(state.script.scenes)} script scenes"
        )

        prompt = self._build_prompt(state)
        llm = get_llm(state.project_config, is_testing=is_testing)
        storyboard: Storyboard = invoke_structured(llm, prompt, Storyboard)

        # ------------------------------------------------------------------
        # Deterministic validation — raises ValueError on any failure,
        # which triggers BaseAgent retry mechanism (up to max_retries).
        # ------------------------------------------------------------------
        self._validate(storyboard, state)

        # Derive total_duration from scene durations (never trust the LLM for this)
        storyboard.total_duration = sum(scene.duration for scene in storyboard.scenes)

        # Bind project_id to the storyboard
        storyboard.project_id = state.project_id

        logger.info(
            f"[StoryboardAgent] Storyboard complete: {len(storyboard.scenes)} scenes, "
            f"{storyboard.total_duration:.1f}s total"
        )
        return {"storyboard": storyboard}

    # ------------------------------------------------------------------
    # Prompt construction
    # ------------------------------------------------------------------

    def _build_prompt(self, state: VideoProjectState) -> str:
        research = state.research
        plan = state.plan
        script = state.script

        facts_text = "\n".join([f"- {f.claim}" for f in research.facts]) if research.facts else "No facts available."
        sources_text = "\n".join([f"- {s.title}: {s.url}" for s in research.sources]) if research.sources else "No sources."

        plan_scenes_text = "\n".join([
            f"Scene {s.scene_id}: Purpose={s.purpose} | Visual Goal={s.visual_goal} | "
            f"Narration Goal={s.narration_goal} | Target Duration={s.estimated_duration}s"
            for s in plan.scenes
        ])

        script_scenes_text = "\n".join([
            f"Scene {s.scene_id} [{(s.word_count / script.narration_wpm * 60):.1f}s]:\n  Narration: {s.narration}\n  Key Message: {s.key_message}"
            for s in script.scenes
        ])

        return f"""{self.system_prompt}

==================================================
RESEARCH CONTEXT
==================================================
Topic: {research.topic}
Summary: {research.summary}

Facts:
{facts_text}

Sources:
{sources_text}

==================================================
VIDEO PLAN (Scene Structure)
==================================================
Objective: {plan.objective}
Target Audience: {plan.target_audience}
Narrative Structure: {plan.narrative_structure}
Total Scenes: {plan.scene_count}

Scene Breakdown:
{plan_scenes_text}

==================================================
SCRIPT (Narration — DO NOT REWRITE)
==================================================
{script_scenes_text}

==================================================
TASK
==================================================
Create a StoryboardScene for EVERY scene listed above.
StoryboardScene.scene_id must exactly match ScriptScene.scene_id.
Use ScriptScene.estimated_duration as the target for scene duration.
Do NOT include total_duration or project_id in your output.
Return a valid Storyboard JSON object only.
"""

    # ------------------------------------------------------------------
    # Deterministic validation (pure Python — no LLM calls)
    # ------------------------------------------------------------------

    def _validate(self, storyboard: Storyboard, state: VideoProjectState) -> None:
        """
        Validates the LLM-generated storyboard against strict structural rules.
        Raises ValueError on any failure, triggering BaseAgent retry.
        """
        if not storyboard.scenes:
            raise ValueError("Storyboard validation failed: no scenes were generated.")

        # Rule: all scene durations > 0
        bad_durations = [s.scene_id for s in storyboard.scenes if s.duration <= 0]
        if bad_durations:
            raise ValueError(
                f"Storyboard validation failed: scene(s) {bad_durations} have duration <= 0."
            )

        # Rule: scene_ids must be unique
        scene_ids = [s.scene_id for s in storyboard.scenes]
        if len(scene_ids) != len(set(scene_ids)):
            from collections import Counter
            dupes = [sid for sid, count in Counter(scene_ids).items() if count > 1]
            raise ValueError(
                f"Storyboard validation failed: duplicate scene_id(s) found: {dupes}."
            )

        # Rule: storyboard scene_id set must EXACTLY equal script scene_id set
        script_ids = {s.scene_id for s in state.script.scenes}
        board_ids = set(scene_ids)
        if board_ids != script_ids:
            missing = script_ids - board_ids
            extra = board_ids - script_ids
            raise ValueError(
                f"Storyboard validation failed: scene ID mismatch with script. "
                f"Missing: {missing}, Extra: {extra}. "
                f"Script IDs: {sorted(script_ids)}, Storyboard IDs: {sorted(board_ids)}."
            )

        # Rule: visual_goal must be non-empty
        missing_goal = [s.scene_id for s in storyboard.scenes if not s.visual_goal.strip()]
        if missing_goal:
            raise ValueError(
                f"Storyboard validation failed: scene(s) {missing_goal} have an empty visual_goal."
            )

        # Rule: visual_type must be a valid VisualType enum member
        for scene in storyboard.scenes:
            if not isinstance(scene.visual_type, VisualType):
                try:
                    VisualType(scene.visual_type)
                except ValueError:
                    raise ValueError(
                        f"Storyboard validation failed: scene {scene.scene_id} has "
                        f"invalid visual_type '{scene.visual_type}'. "
                        f"Valid values: {[e.value for e in VisualType]}."
                    )

        # Rule: asset descriptions must be non-empty
        for scene in storyboard.scenes:
            for asset in scene.required_assets:
                if not asset.description.strip():
                    raise ValueError(
                        f"Storyboard validation failed: scene {scene.scene_id} has an "
                        f"asset with an empty description."
                    )

        # Rule: renderer_hint must not be ffmpeg for creative visual scenes
        for scene in storyboard.scenes:
            if scene.renderer_hint == RendererHint.FFMPEG:
                raise ValueError(
                    f"Storyboard validation failed: scene {scene.scene_id} has invalid creative "
                    f"renderer_hint 'ffmpeg'. FFmpeg is not a creative renderer engine."
                )


        logger.debug(
            f"[StoryboardAgent] Validation passed: {len(storyboard.scenes)} scenes, "
            f"IDs {sorted(board_ids)}"
        )
