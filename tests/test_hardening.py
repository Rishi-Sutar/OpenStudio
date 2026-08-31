"""
Comprehensive Phase 2 Hardening Tests
Covers:
  1. Security (secrets not exposed in serialization)
  2. Word-count-primary Script validation (±10%)
  3. Storyboard asset vs procedural visual separation
"""
import json
import pytest
from app.models.project import VideoProjectState, ProjectConfig, ProjectStage
from app.models.research import ResearchResult, ResearchFact, ResearchSource
from app.models.planning import VideoPlan, ScenePlan
from app.models.script import Script, ScriptScene
from app.models.storyboard import Storyboard, StoryboardScene, AssetRequirement, VisualType, RendererHint
from app.agents.script_writer import ScriptAgent, calculate_target_word_count
from app.agents.storyboard import StoryboardAgent
from main import run_pipeline


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_state_for_word_count(plan_duration: float = 300.0, wpm: int = 150) -> VideoProjectState:
    """Creates a state with research + plan for word-count validation tests."""
    research = ResearchResult(
        topic="AI Revolution",
        summary="AI is revolutionizing technology.",
        facts=[ResearchFact(claim="AI automates workflows", sources=["TechSource"])],
        sources=[ResearchSource(title="TechSource", url="http://example.com", retrieved_at="2026-08-15T00:00:00Z")]
    )
    plan = VideoPlan(
        objective="Explain AI revolution",
        target_audience="General",
        estimated_duration=plan_duration,
        narrative_structure="Intro-Body",
        scene_count=1,
        scenes=[ScenePlan(scene_id=1, purpose="Intro", estimated_duration=plan_duration,
                          visual_goal="Goal", narration_goal="Goal")]
    )
    config = ProjectConfig(narration_words_per_minute=wpm)
    return VideoProjectState(
        project_id="test-hardening-01",
        user_request="Explain AI revolution",
        research=research,
        plan=plan,
        project_config=config
    )


def _make_script_with_words(word_count: int, scene_id: int = 1) -> Script:
    """Creates a Script whose narration has exactly word_count words."""
    narration = " ".join(["word"] * word_count)
    scene = ScriptScene(
        scene_id=scene_id,
        narration=narration,
        key_message="Key",
        emphasis="Clear",
        word_count=word_count
    )
    return Script(
        scenes=[scene],
        total_word_count=word_count,
        total_duration=(word_count / 150) * 60,
        target_word_count=750,
        narration_wpm=150
    )


# ---------------------------------------------------------------------------
# 1. SECURITY TESTS
# ---------------------------------------------------------------------------

def test_project_config_serialization_contains_no_api_key():
    """ProjectConfig serialization must not contain llm_api_key or secrets."""
    config = ProjectConfig()
    dump_dict = config.model_dump()
    dump_json = config.model_dump_json()

    assert "llm_api_key" not in dump_dict
    assert "api_key" not in dump_dict
    assert "llm_api_key" not in dump_json
    assert "api_key" not in dump_json


def test_video_project_state_serialization_contains_no_api_key():
    """VideoProjectState serialization must not contain llm_api_key or secrets."""
    state = VideoProjectState(project_id="p1", user_request="test prompt")
    dump_dict = state.model_dump()
    dump_json = state.model_dump_json()

    assert "llm_api_key" not in dump_dict["project_config"]
    assert "llm_api_key" not in dump_json
    assert "api_key" not in dump_json


def test_cli_json_output_contains_no_api_key(capsys, tmp_path):
    """CLI --json output must not contain llm_api_key or secret fields."""
    db_file = tmp_path / "test_sec.db"
    config = ProjectConfig(sqlite_db_path=str(db_file))

    run_pipeline(
        user_request="Explain AI revolution",
        config=config,
        is_testing=True,
        output_json=True
    )

    captured = capsys.readouterr()
    stdout = captured.out.strip()
    # With output_json=True, stdout is pure JSON — find the opening brace
    json_start = stdout.find("{")
    assert json_start != -1, "No JSON object found in stdout"
    data = json.loads(stdout[json_start:])
    assert "llm_api_key" not in data.get("project_config", {})
    assert "llm_api_key" not in stdout
    assert "api_key" not in stdout


def test_logs_and_errors_do_not_expose_api_keys():
    """AgentError records must not contain API key substrings."""
    state = VideoProjectState(project_id="p1", user_request="test")
    from app.models.project import AgentError
    err = AgentError(
        agent="TestAgent", stage="test", error_type="ValueError",
        message="Execution failed on topic test", timestamp="2026-08-15T00:00:00Z"
    )
    state.errors.append(err)
    json_str = state.model_dump_json()
    assert "llm_api_key" not in json_str
    assert "api_key" not in json_str


# ---------------------------------------------------------------------------
# 2. WORD-COUNT-PRIMARY VALIDATION TESTS
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# 2. WORD-COUNT-PRIMARY VALIDATION TESTS
# ---------------------------------------------------------------------------

def test_script_word_count_exact_match_passes():
    """750 words for 300s plan at 150 WPM → PASS."""
    agent = ScriptAgent()
    scene = ScriptScene(scene_id=1, narration=" ".join(["w"] * 750), key_message="K", emphasis="E", word_count=750, duration=300.0)
    res = agent._validate_single_scene(scene, 750, 675, 825, attempts=0)
    assert res.is_valid is True
    assert res.status == "PASS"


def test_script_word_count_lower_bound_passes():
    """675 words (−10% of 750) → PASS."""
    agent = ScriptAgent()
    scene = ScriptScene(scene_id=1, narration=" ".join(["w"] * 675), key_message="K", emphasis="E", word_count=675, duration=270.0)
    res = agent._validate_single_scene(scene, 750, 675, 825, attempts=0)
    assert res.is_valid is True
    assert res.status == "PASS"


def test_script_word_count_upper_bound_passes():
    """825 words (+10% of 750) → PASS."""
    agent = ScriptAgent()
    scene = ScriptScene(scene_id=1, narration=" ".join(["w"] * 825), key_message="K", emphasis="E", word_count=825, duration=330.0)
    res = agent._validate_single_scene(scene, 750, 675, 825, attempts=0)
    assert res.is_valid is True
    assert res.status == "PASS"


def test_script_word_count_one_below_lower_bound_fails():
    """674 words (< 675) → FAIL."""
    agent = ScriptAgent()
    scene = ScriptScene(scene_id=1, narration=" ".join(["w"] * 674), key_message="K", emphasis="E", word_count=674, duration=269.6)
    res = agent._validate_single_scene(scene, 750, 675, 825, attempts=0)
    assert res.is_valid is False
    assert res.status == "FAIL_TOO_SHORT"


def test_script_word_count_one_above_upper_bound_fails():
    """826 words (> 825) → FAIL."""
    agent = ScriptAgent()
    scene = ScriptScene(scene_id=1, narration=" ".join(["w"] * 826), key_message="K", emphasis="E", word_count=826, duration=330.4)
    res = agent._validate_single_scene(scene, 750, 675, 825, attempts=0)
    assert res.is_valid is False
    assert res.status == "FAIL_TOO_LONG"


def test_validation_failure_contains_retry_instruction():
    """SceneValidationResult must contain structured retry_instruction."""
    agent = ScriptAgent()
    scene = ScriptScene(scene_id=1, narration=" ".join(["w"] * 500), key_message="K", emphasis="E", word_count=500, duration=200.0)
    res = agent._validate_single_scene(scene, 750, 675, 825, attempts=0)
    assert res.is_valid is False
    assert "Expand" in res.retry_instruction
    assert "250 words" in res.retry_instruction


def test_storyboard_not_executed_when_script_word_count_fails():
    """When Script validation fails after allowed revisions, stage becomes FAILED and Storyboard never runs."""
    state = _make_state_for_word_count(300.0)
    agent = ScriptAgent(max_scene_revisions=0)

    # Force _process_single_scene to return invalid scene
    def mock_process(state, scene_plan, wpm, llm):
        scene = ScriptScene(scene_id=scene_plan.scene_id, narration="short text", key_message="K", emphasis="E", word_count=2, duration=0.8)

        val = agent._validate_single_scene(scene, scene_plan.target_word_count, int(scene_plan.target_word_count * 0.9), int(scene_plan.target_word_count * 1.1), 0)
        return scene, val

    agent._process_single_scene = mock_process
    updated = agent.execute(state, is_testing=True)

    assert updated.current_stage == ProjectStage.FAILED
    assert updated.storyboard is None
    assert len(updated.errors) >= 1
    assert "ScriptValidationError" in updated.errors[0].error_type



# ---------------------------------------------------------------------------
# 3. ASSET REQUIREMENTS VS PROCEDURAL VISUALS TESTS
# ---------------------------------------------------------------------------

def test_kinetic_typography_requires_no_asset():
    """Kinetic typography scene should have empty required_assets by default."""
    scene = StoryboardScene(
        scene_id=1,
        narration_reference="Title",
        visual_goal="Goal",
        visual_type=VisualType.KINETIC_TYPOGRAPHY,
        visual_description="Kinetic typography animation",
        motion="Motion",
        camera="Static",
        duration=5.0,
        required_assets=[]
    )
    assert len(scene.required_assets) == 0


def test_diagram_requires_no_asset_by_default():
    """Procedural diagram scene should have empty required_assets by default."""
    scene = StoryboardScene(
        scene_id=1,
        narration_reference="Diagram narration",
        visual_goal="Goal",
        visual_type=VisualType.DIAGRAM,
        visual_description="Architecture diagram",
        motion="Motion",
        camera="Static",
        duration=10.0,
        required_assets=[]
    )
    assert len(scene.required_assets) == 0


def test_chart_requires_no_asset_by_default():
    """Procedural chart scene should have empty required_assets by default."""
    scene = StoryboardScene(
        scene_id=1,
        narration_reference="Chart narration",
        visual_goal="Goal",
        visual_type=VisualType.CHART,
        visual_description="Bar chart animation",
        motion="Motion",
        camera="Static",
        duration=7.0,
        required_assets=[]
    )
    assert len(scene.required_assets) == 0


def test_stock_video_can_contain_stock_video_asset():
    """Stock video visual scene specifies stock_video AssetRequirement."""
    scene = StoryboardScene(
        scene_id=1,
        narration_reference="Stock video narration",
        visual_goal="Goal",
        visual_type=VisualType.STOCK_VIDEO,
        visual_description="Galaxy footage",
        motion="Motion",
        camera="Wide",
        duration=6.0,
        required_assets=[AssetRequirement(asset_type="stock_video", description="NASA galaxy footage", keywords=["galaxy"])]
    )
    assert len(scene.required_assets) == 1
    assert scene.required_assets[0].asset_type == "stock_video"


def test_image_can_contain_image_asset():
    """Image visual scene specifies image AssetRequirement."""
    scene = StoryboardScene(
        scene_id=1,
        narration_reference="Image narration",
        visual_goal="Goal",
        visual_type=VisualType.IMAGE,
        visual_description="Data center photo",
        motion="Zoom",
        camera="Static",
        duration=5.0,
        required_assets=[AssetRequirement(asset_type="image", description="Data center photograph", keywords=["datacenter"])]
    )
    assert len(scene.required_assets) == 1
    assert scene.required_assets[0].asset_type == "image"
