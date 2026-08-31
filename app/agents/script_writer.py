"""
Script Writer Agent Module

Generates scene narration grounded in ResearchResult facts and VideoPlan structure.

Architecture:
    - SCENE-BY-SCENE Generation, Validation, and Locking.
    - Python computes scene target word budgets (largest-remainder method).
    - Each scene is generated independently and validated immediately.
    - If a scene fails word count validation, ONLY that scene is revised adaptively.
    - Valid scenes are LOCKED and never re-prompted or regenerated.
    - All numeric metrics (word_count, duration) are Python-owned and re-calculated.
    - LLM receives separate schemas (ScriptSceneLLMOutput, SingleSceneRevisionLLMOutput) without metric fields.
"""
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional

from app.agents.base import BaseAgent
from app.models.project import VideoProjectState, ProjectStage
from app.models.planning import ScenePlan, VideoPlan
from app.models.script import (
    Script,
    ScriptScene,
    ScriptSceneLLMOutput,
    SingleSceneRevisionLLMOutput,
    SceneValidationResult,
    ScriptValidationResult,
    ScriptValidationError,
)
from app.llm.factory import get_llm, invoke_structured
from app.utils.text import count_words

logger = logging.getLogger(__name__)


def calculate_target_word_count(duration_seconds: float, wpm: int) -> int:
    """Converts a target video duration to a target narration word count."""
    if wpm <= 0:
        wpm = 150
    return int(round((duration_seconds / 60.0) * wpm))


def calculate_duration_from_words(word_count: int, wpm: int) -> float:
    """Derives narration duration from word count."""
    if wpm <= 0:
        return 0.0
    return (word_count / wpm) * 60.0


class ScriptAgent(BaseAgent):
    """
    Script Writer Agent enforcing scene-by-scene generation, validation, and locking.
    """

    def __init__(self, max_scene_revisions: int = 2):
        super().__init__(name="ScriptAgent", stage=ProjectStage.SCRIPT, max_retries=0)
        self.max_scene_revisions = max_scene_revisions
        prompt_path = Path(__file__).parent.parent / "prompts" / "script_writer.md"
        self.system_prompt = (
            prompt_path.read_text(encoding="utf-8")
            if prompt_path.exists()
            else "Write a script grounded in research."
        )

    def execute(self, state: VideoProjectState, is_testing: bool = False, **kwargs) -> VideoProjectState:
        """
        Overrides BaseAgent.execute() so that ScriptAgent owns its authoritative
        scene-by-scene generation/revision loop without BaseAgent restarting the stage.
        """
        from datetime import datetime, timezone
        from app.models.project import AgentExecutionMetadata, AgentError, ProjectStage

        start_time = datetime.now(timezone.utc).isoformat()
        logger.info(f"[{self.name}] Starting execution for stage '{self.stage}' (project_id: {state.project_id})")

        try:
            updated_fields = self._run_stage(state, is_testing=is_testing, **kwargs)
            end_time = datetime.now(timezone.utc).isoformat()

            metadata = AgentExecutionMetadata(
                agent_name=self.name,
                stage=self.stage.value,
                start_time=start_time,
                end_time=end_time,
                status="SUCCESS",
                model=state.project_config.llm_model,
                retry_count=0
            )

            for key, val in updated_fields.items():
                setattr(state, key, val)

            state.execution_metadata.append(metadata)
            if "current_stage" not in updated_fields:
                state.current_stage = self.stage
            logger.info(f"[{self.name}] Successfully completed stage '{self.stage}'")
            return state

        except Exception as e:
            end_time = datetime.now(timezone.utc).isoformat()
            agent_error = AgentError(
                agent=self.name,
                stage=self.stage.value,
                error_type=type(e).__name__,
                message=str(e),
                retryable=False,
                timestamp=end_time
            )
            metadata = AgentExecutionMetadata(
                agent_name=self.name,
                stage=self.stage.value,
                start_time=start_time,
                end_time=end_time,
                status="FAILED",
                model=state.project_config.llm_model,
                error=agent_error,
                retry_count=0
            )
            state.errors.append(agent_error)
            state.execution_metadata.append(metadata)
            state.current_stage = ProjectStage.FAILED
            logger.error(f"[{self.name}] Stage '{self.stage}' failed: {e}")
            return state

    def _run_stage(self, state: VideoProjectState, is_testing: bool = False, **kwargs: Any) -> Dict[str, Any]:
        if not state.research or not state.plan:
            raise ValueError("ScriptAgent requires both research and plan in state.")

        wpm = state.project_config.narration_words_per_minute or 150
        plan = state.plan
        research = state.research

        logger.info(
            f"[ScriptAgent] Generating script scene-by-scene for {len(plan.scenes)} scenes "
            f"(Total Target: {plan.target_word_count} words, WPM: {wpm})"
        )

        llm = get_llm(state.project_config, is_testing=is_testing)
        locked_scenes: List[ScriptScene] = []
        scene_validation_results: List[SceneValidationResult] = []

        # --- Scene-by-Scene Generation & Locking Loop ---
        for scene_plan in plan.scenes:
            locked_scene, val_result = self._process_single_scene(
                state=state,
                scene_plan=scene_plan,
                wpm=wpm,
                llm=llm
            )
            locked_scenes.append(locked_scene)
            scene_validation_results.append(val_result)

        # Assemble final script
        script = Script(
            scenes=locked_scenes,
            target_word_count=plan.target_word_count,
            narration_wpm=wpm
        )

        # Python computes total metrics
        script.total_word_count = sum(s.word_count for s in script.scenes)
        script.total_duration = calculate_duration_from_words(script.total_word_count, wpm)

        # Total consistency assertion
        total_target = plan.target_word_count
        total_min = int(round(total_target * 0.90))
        total_max = int(round(total_target * 1.10))
        total_is_valid = total_min <= script.total_word_count <= total_max

        all_scenes_valid = all(r.is_valid for r in scene_validation_results)
        script_is_valid = all_scenes_valid and total_is_valid

        script_val_result = ScriptValidationResult(
            is_valid=script_is_valid,
            scene_results=scene_validation_results,
            total_target=total_target,
            total_actual=script.total_word_count,
            total_min=total_min,
            total_max=total_max,
            total_is_valid=total_is_valid
        )

        # Assert scene IDs integrity
        assert set(s.scene_id for s in script.scenes) == set(s.scene_id for s in plan.scenes), (
            "Scene IDs mismatch between VideoPlan and generated Script."
        )
        assert len(script.scenes) == len(plan.scenes), "Scene count mismatch."

        if not script_is_valid:
            raise ScriptValidationError(
                validation_result=script_val_result,
                message=f"Script final validation failed: all_scenes_valid={all_scenes_valid}, total_is_valid={total_is_valid}"
            )

        logger.info(
            f"[ScriptAgent] All {len(script.scenes)} scenes locked successfully. "
            f"Total Words: {script.total_word_count}/{plan.target_word_count}, Duration: {script.total_duration:.1f}s"
        )
        return {"script": script}

    def _process_single_scene(
        self,
        state: VideoProjectState,
        scene_plan: ScenePlan,
        wpm: int,
        llm: Any
    ) -> tuple[ScriptScene, SceneValidationResult]:
        """
        Processes a single scene: initial generation, immediate validation, adaptive revision loop, and locking.
        """
        sid = scene_plan.scene_id
        target = scene_plan.target_word_count
        min_w = int(round(target * 0.90))
        max_w = int(round(target * 1.10))

        logger.info(f"[ScriptAgent] Processing Scene {sid} — Target: {target} words ({min_w}–{max_w})")

        # 1. Initial Generation for Scene N
        initial_prompt = self._build_initial_scene_prompt(state, scene_plan, target, min_w, max_w, wpm)
        llm_out: ScriptSceneLLMOutput = invoke_structured(llm, initial_prompt, ScriptSceneLLMOutput)

        # Python computes metrics immediately
        actual_words = count_words(llm_out.narration)
        duration = calculate_duration_from_words(actual_words, wpm)

        current_scene = ScriptScene(
            scene_id=sid,
            narration=llm_out.narration,
            key_message=llm_out.key_message,
            emphasis=llm_out.emphasis,
            transition_hint=llm_out.transition_hint,
            word_count=actual_words,
            duration=duration
        )

        val_result = self._validate_single_scene(current_scene, target, min_w, max_w, attempts=0)

        if val_result.is_valid:
            logger.info(f"[ScriptAgent] Scene {sid} PASSED initial generation: {actual_words}/{target} words. LOCKED.")
            return current_scene, val_result

        # 2. Adaptive Revision Loop for Scene N (up to max_scene_revisions)
        for rev_attempt in range(1, self.max_scene_revisions + 1):
            logger.warning(
                f"[ScriptAgent] Scene {sid} failed validation ({actual_words}/{target} words, status: {val_result.status}). "
                f"Starting Revision Attempt {rev_attempt}/{self.max_scene_revisions}"
            )

            rev_prompt = self._build_scene_revision_prompt(
                state=state,
                scene_plan=scene_plan,
                previous_scene=current_scene,
                val_result=val_result,
                wpm=wpm
            )

            rev_out: SingleSceneRevisionLLMOutput = invoke_structured(llm, rev_prompt, SingleSceneRevisionLLMOutput)

            # Python overwrites metrics immediately
            rev_actual_words = count_words(rev_out.narration)
            rev_duration = calculate_duration_from_words(rev_actual_words, wpm)

            current_scene = ScriptScene(
                scene_id=sid,
                narration=rev_out.narration,
                key_message=rev_out.key_message,
                emphasis=rev_out.emphasis,
                transition_hint=rev_out.transition_hint,
                word_count=rev_actual_words,
                duration=rev_duration
            )

            val_result = self._validate_single_scene(current_scene, target, min_w, max_w, attempts=rev_attempt)

            if val_result.is_valid:
                logger.info(
                    f"[ScriptAgent] Scene {sid} PASSED on Revision {rev_attempt}: "
                    f"{rev_actual_words}/{target} words. LOCKED."
                )
                return current_scene, val_result

        # Failed after all revision attempts
        logger.error(
            f"[ScriptAgent] Scene {sid} FAILED after {self.max_scene_revisions} revisions. "
            f"Target: {target}, Actual: {current_scene.word_count}, Allowed: {min_w}–{max_w}, Last Delta: {val_result.delta:+d}"
        )
        return current_scene, val_result

    def _validate_single_scene(
        self,
        scene: ScriptScene,
        target: int,
        min_w: int,
        max_w: int,
        attempts: int
    ) -> SceneValidationResult:
        actual = scene.word_count
        delta = actual - target
        is_valid = min_w <= actual <= max_w

        if is_valid:
            status = "PASS"
            instruction = ""
        elif actual < min_w:
            status = "FAIL_TOO_SHORT"
            instruction = f"Expand narration by approximately {target - actual} words into the allowed range ({min_w}–{max_w})."
        else:
            status = "FAIL_TOO_LONG"
            instruction = f"Reduce narration by approximately {actual - target} words into the allowed range ({min_w}–{max_w})."

        return SceneValidationResult(
            scene_id=scene.scene_id,
            target_word_count=target,
            actual_word_count=actual,
            min_word_count=min_w,
            max_word_count=max_w,
            delta=delta,
            is_valid=is_valid,
            status=status,
            revision_attempts=attempts,
            retry_instruction=instruction
        )

    def _build_initial_scene_prompt(
        self,
        state: VideoProjectState,
        scene_plan: ScenePlan,
        target: int,
        min_w: int,
        max_w: int,
        wpm: int
    ) -> str:
        facts_text = "\n".join([f"- {f.claim}" for f in state.research.facts]) if state.research and state.research.facts else "No specific facts."

        return f"""{self.system_prompt}

USER TOPIC: {state.user_request}

==================================================
PRODUCTION SCENE SPECIFICATION (SCENE {scene_plan.scene_id})
==================================================
SCENE ID:            {scene_plan.scene_id}
SCENE PURPOSE:       {scene_plan.purpose}
NARRATION GOAL:      {scene_plan.narration_goal}
VISUAL GOAL:         {scene_plan.visual_goal}

PRODUCTION BUDGET CONSTRAINT:
Target word count:   {target} words
Allowed range:       {min_w} – {max_w} words
Narration rate:      {wpm} words per minute

==================================================
GROUNDING FACTS (DO NOT INVENT OUTSIDE THESE)
==================================================
{facts_text}

==================================================
TASK
==================================================
Write narration ONLY for Scene {scene_plan.scene_id}.
- Target approximately {target} words, strictly falling within the allowed range ({min_w} – {max_w} words).
- Ground narration strictly in the Grounding Facts provided above.
- Language must be natural, clear, and appropriate for educational video voiceover.
- Scene ID in output must be exactly {scene_plan.scene_id}.
- Return ONLY a valid ScriptSceneLLMOutput JSON object.
"""

    def _build_scene_revision_prompt(
        self,
        state: VideoProjectState,
        scene_plan: ScenePlan,
        previous_scene: ScriptScene,
        val_result: SceneValidationResult,
        wpm: int
    ) -> str:
        facts_text = "\n".join([f"- {f.claim}" for f in state.research.facts]) if state.research and state.research.facts else "No specific facts."

        if val_result.status == "FAIL_TOO_SHORT":
            required_change = f"approximately +{abs(val_result.delta)} words"
            guidance = f"Expand the previous narration by adding approximately {abs(val_result.delta)} words into the allowed range ({val_result.min_word_count}–{val_result.max_word_count} words). Add explanation depth, appropriate examples, or context."
        else:
            required_change = f"approximately -{abs(val_result.delta)} words"
            guidance = f"Reduce the previous narration by removing approximately {abs(val_result.delta)} words into the allowed range ({val_result.min_word_count}–{val_result.max_word_count} words). Remove repetition and wordiness while keeping core facts."

        return f"""{self.system_prompt}

USER TOPIC: {state.user_request}

==================================================
PREVIOUS NARRATION (SCENE {scene_plan.scene_id})
==================================================
{previous_scene.narration}

==================================================
PRODUCTION BUDGET & REVISION TARGET (SCENE {scene_plan.scene_id})
==================================================
SCENE ID:            {scene_plan.scene_id}
SCENE PURPOSE:       {scene_plan.purpose}
NARRATION GOAL:      {scene_plan.narration_goal}

Target word count:   {val_result.target_word_count} words
Current word count:  {val_result.actual_word_count} words
Allowed range:       {val_result.min_word_count} – {val_result.max_word_count} words
Required change:     {required_change}

==================================================
GROUNDING FACTS (DO NOT INVENT OUTSIDE THESE)
==================================================
{facts_text}

==================================================
REVISION TASK
==================================================
{guidance}
- Preserve existing factual content and narrative direction.
- Do NOT generate a completely new scene from scratch.
- Do NOT add unsupported facts or meaningless filler.
- Scene ID in output must be exactly {scene_plan.scene_id}.
- Return ONLY a valid SingleSceneRevisionLLMOutput JSON object.
"""
