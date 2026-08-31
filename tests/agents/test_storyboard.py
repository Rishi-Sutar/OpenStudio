"""
Tests for StoryboardAgent with MockLLM
Covers: execution, validation, scene ID matching, duration derivation
"""
import pytest
from app.models.project import VideoProjectState, ProjectStage
from app.models.research import ResearchResult, ResearchFact, ResearchSource
from app.models.planning import VideoPlan, ScenePlan
from app.models.script import Script, ScriptScene
from app.models.storyboard import (
    Storyboard, StoryboardScene, AssetRequirement,
    VisualType, TransitionType, RendererHint
)
from app.agents.storyboard import StoryboardAgent


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_full_state(scene_ids: list[int] = None) -> VideoProjectState:
    """Returns a VideoProjectState with research, plan, and script populated."""
    if scene_ids is None:
        scene_ids = [1]

    research = ResearchResult(
        topic="Black holes",
        summary="A black hole is a region of spacetime.",
        facts=[ResearchFact(claim="Black holes bend spacetime", sources=["Wikipedia"])],
        sources=[ResearchSource(title="Black hole", url="https://en.wikipedia.org/wiki/Black_hole", retrieved_at="2026-01-01T00:00:00Z")]
    )

    plan_scenes = [
        ScenePlan(scene_id=sid, purpose="Explain", visual_goal="Show concept",
                  narration_goal="Narrate", estimated_duration=30.0)
        for sid in scene_ids
    ]
    plan = VideoPlan(
        objective="Explain black holes",
        target_audience="General",
        estimated_duration=30.0 * len(scene_ids),
        narrative_structure="Intro-Body",
        scene_count=len(scene_ids),
        scenes=plan_scenes
    )

    script_scenes = [
        ScriptScene(scene_id=sid, narration="Mock narration text",
                    key_message="Key", emphasis="Clear",
                    word_count=3)  # Python-derived: len("Mock narration text".split())
        for sid in scene_ids
    ]
    script = Script(
        scenes=script_scenes,
        total_word_count=3 * len(scene_ids),
        total_duration=30.0 * len(scene_ids),
        target_word_count=3 * len(scene_ids),
        narration_wpm=150
    )

    return VideoProjectState(
        project_id="test-storyboard-01",
        user_request="Explain black holes",
        research=research,
        plan=plan,
        script=script
    )


def _make_storyboard(scene_ids: list[int] = None, duration: float = 30.0) -> Storyboard:
    """Helper to create a valid Storyboard for injection in tests."""
    if scene_ids is None:
        scene_ids = [1]
    return Storyboard(scenes=[
        StoryboardScene(
            scene_id=sid,
            narration_reference="Mock narration text",
            visual_goal="Show a concept",
            visual_type=VisualType.DIAGRAM,
            visual_description="A diagram showing the concept",
            motion="Fade in",
            camera="Wide",
            duration=duration,
            transition=TransitionType.CROSSFADE,
            renderer_hint=RendererHint.REMOTION
        )
        for sid in scene_ids
    ])


# ---------------------------------------------------------------------------
# Happy Path
# ---------------------------------------------------------------------------

class TestStoryboardAgentExecution:
    def test_executes_successfully_with_mock_llm(self):
        """MockLLM returns scene_id=1, state has script scene_id=1 — should pass."""
        state = _make_full_state(scene_ids=[1])
        agent = StoryboardAgent()
        updated = agent.execute(state, is_testing=True)

        assert updated.storyboard is not None
        assert updated.current_stage == ProjectStage.STORYBOARD
        assert len(updated.storyboard.scenes) == 1

    def test_total_duration_is_python_derived(self):
        """total_duration must equal sum of scene durations, not whatever LLM returned."""
        state = _make_full_state(scene_ids=[1])
        agent = StoryboardAgent()
        updated = agent.execute(state, is_testing=True)

        expected = sum(s.duration for s in updated.storyboard.scenes)
        assert updated.storyboard.total_duration == pytest.approx(expected)

    def test_project_id_set_on_storyboard(self):
        state = _make_full_state(scene_ids=[1])
        agent = StoryboardAgent()
        updated = agent.execute(state, is_testing=True)
        assert updated.storyboard.project_id == state.project_id

    def test_execution_metadata_recorded(self):
        state = _make_full_state(scene_ids=[1])
        agent = StoryboardAgent()
        updated = agent.execute(state, is_testing=True)
        assert any(m.stage == "storyboard" for m in updated.execution_metadata)
        assert updated.execution_metadata[-1].status == "SUCCESS"


# ---------------------------------------------------------------------------
# Guard Checks (missing state inputs)
# ---------------------------------------------------------------------------

class TestStoryboardAgentGuards:
    def test_raises_if_research_missing(self):
        state = VideoProjectState(project_id="x", user_request="test")
        state.plan = VideoPlan(objective="O", target_audience="A", estimated_duration=10.0,
                               narrative_structure="S", scene_count=1)
        state.script = Script(scenes=[], total_duration=0, word_count=0)
        agent = StoryboardAgent()
        result = agent.execute(state, is_testing=True)
        assert result.current_stage == ProjectStage.FAILED

    def test_raises_if_plan_missing(self):
        state = VideoProjectState(project_id="x", user_request="test")
        state.research = ResearchResult(topic="T", summary="S")
        state.script = Script(scenes=[], total_duration=0, word_count=0)
        agent = StoryboardAgent()
        result = agent.execute(state, is_testing=True)
        assert result.current_stage == ProjectStage.FAILED

    def test_raises_if_script_missing(self):
        state = VideoProjectState(project_id="x", user_request="test")
        state.research = ResearchResult(topic="T", summary="S")
        state.plan = VideoPlan(objective="O", target_audience="A", estimated_duration=10.0,
                               narrative_structure="S", scene_count=1)
        agent = StoryboardAgent()
        result = agent.execute(state, is_testing=True)
        assert result.current_stage == ProjectStage.FAILED


# ---------------------------------------------------------------------------
# Deterministic Validation
# ---------------------------------------------------------------------------

class TestStoryboardValidation:
    """Tests for _validate() via the agent. Each test injects a bad storyboard
    by monkey-patching _run_stage to bypass MockLLM and return known bad data."""

    def _run_with_bad_storyboard(self, bad_board: Storyboard) -> VideoProjectState:
        """Helper: patches _run_stage to validate a specific (bad) storyboard."""
        state = _make_full_state(scene_ids=[1])
        agent = StoryboardAgent()

        def patched_run(s, is_testing=False, **kwargs):
            agent._validate(bad_board, s)  # Should raise ValueError
            bad_board.total_duration = sum(sc.duration for sc in bad_board.scenes)
            bad_board.project_id = s.project_id
            return {"storyboard": bad_board}

        agent._run_stage = patched_run
        return agent.execute(state, is_testing=True)

    def test_validation_fails_on_duration_zero(self):
        bad = _make_storyboard(scene_ids=[1], duration=0.0)
        result = self._run_with_bad_storyboard(bad)
        assert result.current_stage == ProjectStage.FAILED
        assert any("duration" in e.message.lower() for e in result.errors)

    def test_validation_fails_on_negative_duration(self):
        bad = _make_storyboard(scene_ids=[1], duration=-5.0)
        result = self._run_with_bad_storyboard(bad)
        assert result.current_stage == ProjectStage.FAILED

    def test_validation_fails_on_duplicate_scene_ids(self):
        bad = Storyboard(scenes=[
            StoryboardScene(scene_id=1, narration_reference="n", visual_goal="g",
                            visual_type=VisualType.IMAGE, visual_description="d",
                            motion="m", camera="c", duration=10.0),
            StoryboardScene(scene_id=1, narration_reference="n", visual_goal="g",
                            visual_type=VisualType.IMAGE, visual_description="d",
                            motion="m", camera="c", duration=10.0),
        ])
        result = self._run_with_bad_storyboard(bad)
        assert result.current_stage == ProjectStage.FAILED
        assert any("duplicate" in e.message.lower() for e in result.errors)

    def test_validation_fails_on_scene_id_mismatch_missing(self):
        """Storyboard has scene_id=2 but script has scene_id=1."""
        bad = _make_storyboard(scene_ids=[2], duration=10.0)
        result = self._run_with_bad_storyboard(bad)
        assert result.current_stage == ProjectStage.FAILED
        assert any("mismatch" in e.message.lower() for e in result.errors)

    def test_validation_fails_on_extra_scene_ids(self):
        """Storyboard has scene_ids [1,2] but script only has [1]."""
        bad = _make_storyboard(scene_ids=[1, 2], duration=10.0)
        result = self._run_with_bad_storyboard(bad)
        assert result.current_stage == ProjectStage.FAILED

    def test_validation_fails_on_empty_visual_goal(self):
        bad = Storyboard(scenes=[
            StoryboardScene(scene_id=1, narration_reference="n", visual_goal="   ",
                            visual_type=VisualType.IMAGE, visual_description="d",
                            motion="m", camera="c", duration=10.0),
        ])
        result = self._run_with_bad_storyboard(bad)
        assert result.current_stage == ProjectStage.FAILED
        assert any("visual_goal" in e.message.lower() for e in result.errors)

    def test_validation_fails_on_empty_asset_description(self):
        bad = Storyboard(scenes=[
            StoryboardScene(
                scene_id=1, narration_reference="n", visual_goal="goal",
                visual_type=VisualType.IMAGE, visual_description="d",
                motion="m", camera="c", duration=10.0,
                required_assets=[AssetRequirement(asset_type="image", description="   ")]
            )
        ])
        result = self._run_with_bad_storyboard(bad)
        assert result.current_stage == ProjectStage.FAILED

    def test_valid_storyboard_passes_validation(self):
        """A correctly formed storyboard should pass all validation checks."""
        state = _make_full_state(scene_ids=[1])
        agent = StoryboardAgent()
        good = _make_storyboard(scene_ids=[1], duration=30.0)
        # Should not raise
        agent._validate(good, state)

    def test_validation_fails_on_creative_ffmpeg_renderer_hint(self):
        """A creative scene with renderer_hint='ffmpeg' must fail validation."""
        bad = Storyboard(scenes=[
            StoryboardScene(
                scene_id=1, narration_reference="n", visual_goal="goal",
                visual_type=VisualType.KINETIC_TYPOGRAPHY, visual_description="d",
                motion="m", camera="c", duration=10.0,
                renderer_hint=RendererHint.FFMPEG
            )
        ])
        result = self._run_with_bad_storyboard(bad)
        assert result.current_stage == ProjectStage.FAILED
        assert any("ffmpeg" in e.message.lower() for e in result.errors)

