"""
Comprehensive Tests for Scene-by-Scene Script Generation, Word Budgets, and Convergence

Covers:
  1. Largest-remainder method exact sum invariant: sum(scene.target_word_count) == plan.target_word_count
  2. Per-scene boundary validation (±10%)
  3. Script success condition: ALL scenes valid AND total valid
  4. Scene-by-scene locking: valid scenes remain byte-for-byte UNCHANGED during revisions
  5. Targeted revision prompt containing previous narration text
  6. Python deterministic metric overwrite (LLM word_count/duration NEVER trusted)
  7. Groq json_mode optimization (direct json_mode invocation, no 400 error)
  8. BaseAgent non-duplication (ScriptAgent owns revision loop, BaseAgent retry_count is 0)
  9. Regression test for 5-scene 360s plan (900 words)
"""
import pytest
from app.agents.planner import compute_scene_word_budgets
from app.agents.script_writer import (
    ScriptAgent,
    calculate_target_word_count,
    calculate_duration_from_words,
)
from app.models.project import VideoProjectState, ProjectConfig, ProjectStage
from app.models.research import ResearchResult, ResearchFact, ResearchSource
from app.models.planning import VideoPlan, ScenePlan
from app.models.script import (
    Script,
    ScriptScene,
    ScriptSceneLLMOutput,
    SingleSceneRevisionLLMOutput,
    ScriptValidationError,
)
from app.utils.text import count_words
from app.llm.factory import invoke_structured, get_llm, MockLLM


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_state_multi_scene(durations: list[float], wpm: int = 150) -> VideoProjectState:
    scenes = [
        ScenePlan(
            scene_id=i + 1,
            purpose=f"Purpose {i + 1}",
            estimated_duration=d,
            visual_goal=f"Visual {i + 1}",
            narration_goal=f"Narrate {i + 1}"
        )
        for i, d in enumerate(durations)
    ]
    total_duration = sum(durations)
    plan = VideoPlan(
        objective="Explain El Nino",
        target_audience="General",
        estimated_duration=total_duration,
        narrative_structure="Intro-Body-Outro",
        scene_count=len(scenes),
        scenes=scenes
    )
    plan = compute_scene_word_budgets(plan, wpm=wpm)

    research = ResearchResult(
        topic="El Nino",
        summary="El Nino summary",
        facts=[ResearchFact(claim="Ocean temperatures rise", sources=["NOAA"])],
        sources=[ResearchSource(title="NOAA", url="http://noaa.gov", retrieved_at="2026-08-16T00:00:00Z")]
    )

    config = ProjectConfig(narration_words_per_minute=wpm)
    return VideoProjectState(
        project_id="test-el-nino-01",
        user_request="El nino effect of environment",
        research=research,
        plan=plan,
        project_config=config
    )


# ---------------------------------------------------------------------------
# 1. Largest-Remainder Rounding & Sum Invariant
# ---------------------------------------------------------------------------

class TestLargestRemainderRounding:

    def test_exact_sum_invariant_with_fractional_durations(self):
        """
        Durations that produce fractional word targets:
        Scene 1: 30s -> 75w
        Scene 2: 45s -> 112.5w -> floor 112, rem 0.5
        Scene 3: 45s -> 112.5w -> floor 112, rem 0.5
        Total duration = 120s -> 300 words.
        Largest-remainder method distributes remainder words to ensure sum == 300 EXACTLY.
        """
        plan = VideoPlan(
            objective="Obj",
            target_audience="Aud",
            estimated_duration=120.0,
            narrative_structure="N",
            scene_count=3,
            scenes=[
                ScenePlan(scene_id=1, purpose="P1", estimated_duration=30.0, visual_goal="V", narration_goal="N"),
                ScenePlan(scene_id=2, purpose="P2", estimated_duration=45.0, visual_goal="V", narration_goal="N"),
                ScenePlan(scene_id=3, purpose="P3", estimated_duration=45.0, visual_goal="V", narration_goal="N"),
            ]
        )
        plan = compute_scene_word_budgets(plan, wpm=150)

        assert plan.target_word_count == 300
        assert sum(s.target_word_count for s in plan.scenes) == 300
        assert plan.scenes[0].target_word_count == 75
        # 112 + 113 or 113 + 112 depending on tie breaker (scene_id ascending -> scene 2 gets +1)
        assert plan.scenes[1].target_word_count == 113
        assert plan.scenes[2].target_word_count == 112

    def test_5_scene_360s_plan_budgets(self):
        """
        360s total duration at 150 WPM -> 900 total target words.
        Durations: 30s, 60s, 90s, 120s, 60s
        Targets: 75, 150, 225, 300, 150 -> Sum = 900
        """
        state = _make_state_multi_scene([30.0, 60.0, 90.0, 120.0, 60.0], wpm=150)
        plan = state.plan

        assert plan.target_word_count == 900
        assert [s.target_word_count for s in plan.scenes] == [75, 150, 225, 300, 150]
        assert sum(s.target_word_count for s in plan.scenes) == 900


# ---------------------------------------------------------------------------
# 2. Per-Scene Boundary Validation
# ---------------------------------------------------------------------------

class TestPerSceneBoundaryValidation:

    def test_target_225_boundary_values(self):
        """Target 225 words: allowed min = 202, allowed max = 248."""
        agent = ScriptAgent()
        scene_plan = ScenePlan(
            scene_id=1, purpose="P", estimated_duration=90.0,
            target_word_count=225, visual_goal="V", narration_goal="N"
        )
        min_w, max_w = 202, 248

        # 202 words -> PASS
        s202 = ScriptScene(scene_id=1, narration=" ".join(["w"] * 202), key_message="K", emphasis="E", word_count=202, duration=80.8)
        val202 = agent._validate_single_scene(s202, 225, min_w, max_w, attempts=0)
        assert val202.is_valid is True
        assert val202.status == "PASS"

        # 248 words -> PASS
        s248 = ScriptScene(scene_id=1, narration=" ".join(["w"] * 248), key_message="K", emphasis="E", word_count=248, duration=99.2)
        val248 = agent._validate_single_scene(s248, 225, min_w, max_w, attempts=0)
        assert val248.is_valid is True

        # 201 words -> FAIL_TOO_SHORT
        s201 = ScriptScene(scene_id=1, narration=" ".join(["w"] * 201), key_message="K", emphasis="E", word_count=201, duration=80.4)
        val201 = agent._validate_single_scene(s201, 225, min_w, max_w, attempts=0)
        assert val201.is_valid is False
        assert val201.status == "FAIL_TOO_SHORT"

        # 249 words -> FAIL_TOO_LONG
        s249 = ScriptScene(scene_id=1, narration=" ".join(["w"] * 249), key_message="K", emphasis="E", word_count=249, duration=99.6)
        val249 = agent._validate_single_scene(s249, 225, min_w, max_w, attempts=0)
        assert val249.is_valid is False
        assert val249.status == "FAIL_TOO_LONG"


# ---------------------------------------------------------------------------
# 3. Scene-by-Scene Locking & Byte-for-Byte Preservation
# ---------------------------------------------------------------------------

class TestSceneLockingAndBytePreservation:

    def test_valid_scenes_are_locked_and_byte_for_byte_unchanged(self):
        """
        Simulate processing 3 scenes where Scene 1 passes immediately,
        Scene 2 fails initial generation but passes on revision 1,
        Scene 3 passes immediately.
        Verify Scene 1 and Scene 3 narrations are byte-for-byte unchanged.
        """
        state = _make_state_multi_scene([30.0, 60.0, 30.0], wpm=150)
        # Targets: Scene 1 = 75, Scene 2 = 150, Scene 3 = 75
        agent = ScriptAgent()

        initial_scene1_text = " ".join(["alpha"] * 75)
        initial_scene2_text_short = " ".join(["beta"] * 100)  # Short (target 150, min 135)
        revised_scene2_text = " ".join(["beta"] * 150)        # Correct
        initial_scene3_text = " ".join(["gamma"] * 75)

        calls = []

        def mock_invoke_structured(llm, prompt, schema):
            calls.append((schema.__name__, prompt))
            if schema.__name__ == "ScriptSceneLLMOutput":
                if "SCENE ID:            1" in prompt or "SCENE ID:\n1" in prompt:
                    return ScriptSceneLLMOutput(scene_id=1, narration=initial_scene1_text, key_message="K1", emphasis="E1")
                elif "SCENE ID:            2" in prompt or "SCENE ID:\n2" in prompt:
                    return ScriptSceneLLMOutput(scene_id=2, narration=initial_scene2_text_short, key_message="K2", emphasis="E2")
                elif "SCENE ID:            3" in prompt or "SCENE ID:\n3" in prompt:
                    return ScriptSceneLLMOutput(scene_id=3, narration=initial_scene3_text, key_message="K3", emphasis="E3")
            elif schema.__name__ == "SingleSceneRevisionLLMOutput":
                # Single scene revision for Scene 2
                assert "PREVIOUS NARRATION (SCENE 2)" in prompt
                assert initial_scene2_text_short in prompt
                return SingleSceneRevisionLLMOutput(scene_id=2, narration=revised_scene2_text, key_message="K2", emphasis="E2")
            raise ValueError(f"Unexpected schema {schema.__name__}")

        # Inject mock
        import app.agents.script_writer as sw_mod
        orig_invoke = sw_mod.invoke_structured
        sw_mod.invoke_structured = mock_invoke_structured

        try:
            result = agent._run_stage(state, is_testing=True)
            script: Script = result["script"]

            assert script.scenes[0].narration == initial_scene1_text  # BYTE-FOR-BYTE UNCHANGED
            assert script.scenes[1].narration == revised_scene2_text # REVISED
            assert script.scenes[2].narration == initial_scene3_text  # BYTE-FOR-BYTE UNCHANGED

            assert script.scenes[0].word_count == 75
            assert script.scenes[1].word_count == 150
            assert script.scenes[2].word_count == 75
            assert script.total_word_count == 300

        finally:
            sw_mod.invoke_structured = orig_invoke


# ---------------------------------------------------------------------------
# 4. Deterministic Python Metric Overwrite
# ---------------------------------------------------------------------------

class TestPythonMetricOverwrite:

    def test_python_overwrites_llm_word_count_and_duration(self):
        """Python count_words() and duration formula overwrite LLM output."""
        text = "One two three four five six seven eight nine ten"
        wc = count_words(text)
        assert wc == 10

        dur = calculate_duration_from_words(10, 150)
        assert dur == pytest.approx(4.0)  # (10 / 150) * 60 = 4.0s


# ---------------------------------------------------------------------------
# 5. Script Success Condition
# ---------------------------------------------------------------------------

class TestScriptSuccessCondition:

    def test_script_validation_fails_if_any_scene_is_invalid(self):
        """Even if total word count is valid, if 1 scene is invalid, ScriptValidationError is raised."""
        state = _make_state_multi_scene([30.0, 60.0], wpm=150)
        agent = ScriptAgent(max_scene_revisions=0)  # No revisions allowed

        scene1_text = " ".join(["a"] * 75)
        scene2_too_short = " ".join(["b"] * 50)  # target 150, min 135

        def mock_invoke(llm, prompt, schema):
            if "SCENE ID:            1" in prompt:
                return ScriptSceneLLMOutput(scene_id=1, narration=scene1_text, key_message="K", emphasis="E")
            return ScriptSceneLLMOutput(scene_id=2, narration=scene2_too_short, key_message="K", emphasis="E")

        import app.agents.script_writer as sw_mod
        orig = sw_mod.invoke_structured
        sw_mod.invoke_structured = mock_invoke

        try:
            with pytest.raises(ScriptValidationError) as exc_info:
                agent._run_stage(state, is_testing=True)

            err = exc_info.value
            assert err.validation_result.is_valid is False
            assert err.validation_result.scene_results[0].is_valid is True
            assert err.validation_result.scene_results[1].is_valid is False
        finally:
            sw_mod.invoke_structured = orig


# ---------------------------------------------------------------------------
# 6. Groq JSON Mode Direct Invocation
# ---------------------------------------------------------------------------

class TestGroqJsonModeOptimization:

    def test_groq_provider_invokes_json_mode_directly(self):
        """When provider is groq, invoke_structured uses method='json_mode' directly."""
        class MockGroqLLM:
            def __init__(self):
                self._provider = "groq"
                self.base_url = "https://api.groq.com/openai/v1"
                self.calls = []

            def with_structured_output(self, schema, method=None):
                self.calls.append(method)
                class MockBound:
                    def invoke(s, prompt):
                        return ScriptSceneLLMOutput(scene_id=1, narration="a b c", key_message="k", emphasis="e")
                return MockBound()

        llm = MockGroqLLM()
        res = invoke_structured(llm, "test prompt", ScriptSceneLLMOutput)
        assert isinstance(res, ScriptSceneLLMOutput)
        # Verify first call was method="json_mode" directly
        assert llm.calls == ["json_mode"]


# ---------------------------------------------------------------------------
# 7. BaseAgent Non-Duplication
# ---------------------------------------------------------------------------

class TestBaseAgentNonDuplication:

    def test_script_agent_execute_does_not_trigger_base_agent_retry_loop(self):
        """ScriptAgent overrides execute() so BaseAgent retry loop is not triggered."""
        state = _make_state_multi_scene([30.0], wpm=150)
        agent = ScriptAgent()

        # Mock _run_stage to succeed
        def mock_run(s, **kw):
            scene = ScriptScene(scene_id=1, narration=" ".join(["w"] * 75), key_message="K", emphasis="E", word_count=75, duration=30.0)
            return {"script": Script(scenes=[scene], total_word_count=75, total_duration=30.0, target_word_count=75, narration_wpm=150)}

        agent._run_stage = mock_run
        updated = agent.execute(state, is_testing=True)

        assert updated.current_stage == ProjectStage.SCRIPT
        assert len(updated.execution_metadata) == 1
        assert updated.execution_metadata[0].retry_count == 0  # Zero retries at BaseAgent level


# ---------------------------------------------------------------------------
# 8. Regression Test for El Nino 5-Scene 360s Plan (900 words)
# ---------------------------------------------------------------------------

class TestElNinoRegression:

    def test_el_nino_5_scene_workflow_convergence(self):
        """
        Regression test: 5 scenes, 360s plan, 900 target words.
        Simulate Scene 3 failing initial generation (short by 50 words),
        and passing on Revision 1.
        Verify workflow converges cleanly with 5 locked scenes.
        """
        state = _make_state_multi_scene([30.0, 60.0, 90.0, 120.0, 60.0], wpm=150)
        # Targets: 75, 150, 225, 300, 150 = 900 words
        agent = ScriptAgent()

        s1_text = " ".join(["w1"] * 75)
        s2_text = " ".join(["w2"] * 150)
        s3_initial_short = " ".join(["w3"] * 170)  # Target 225 (min 202) -> FAIL
        s3_revised = " ".join(["w3"] * 225)        # Target 225 -> PASS
        s4_text = " ".join(["w4"] * 300)
        s5_text = " ".join(["w5"] * 150)

        def mock_invoke(llm, prompt, schema):
            if schema.__name__ == "ScriptSceneLLMOutput":
                if "SCENE ID:            1" in prompt:
                    return ScriptSceneLLMOutput(scene_id=1, narration=s1_text, key_message="K1", emphasis="E1")
                elif "SCENE ID:            2" in prompt:
                    return ScriptSceneLLMOutput(scene_id=2, narration=s2_text, key_message="K2", emphasis="E2")
                elif "SCENE ID:            3" in prompt:
                    return ScriptSceneLLMOutput(scene_id=3, narration=s3_initial_short, key_message="K3", emphasis="E3")
                elif "SCENE ID:            4" in prompt:
                    return ScriptSceneLLMOutput(scene_id=4, narration=s4_text, key_message="K4", emphasis="E4")
                elif "SCENE ID:            5" in prompt:
                    return ScriptSceneLLMOutput(scene_id=5, narration=s5_text, key_message="K5", emphasis="E5")
            elif schema.__name__ == "SingleSceneRevisionLLMOutput":
                assert "PREVIOUS NARRATION (SCENE 3)" in prompt
                assert s3_initial_short in prompt
                return SingleSceneRevisionLLMOutput(scene_id=3, narration=s3_revised, key_message="K3", emphasis="E3")

            raise ValueError(f"Unexpected prompt/schema: {schema.__name__}")

        import app.agents.script_writer as sw_mod
        orig = sw_mod.invoke_structured
        sw_mod.invoke_structured = mock_invoke

        try:
            result = agent._run_stage(state, is_testing=True)
            script: Script = result["script"]

            assert len(script.scenes) == 5
            assert script.scenes[0].narration == s1_text
            assert script.scenes[1].narration == s2_text
            assert script.scenes[2].narration == s3_revised
            assert script.scenes[3].narration == s4_text
            assert script.scenes[4].narration == s5_text

            assert script.total_word_count == 900
            assert script.total_duration == pytest.approx(360.0)

        finally:
            sw_mod.invoke_structured = orig
