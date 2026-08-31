"""
Graph tests for Phase 2 — Storyboard workflow
Verifies full pipeline: INIT -> RESEARCH -> PLANNING -> SCRIPT -> STORYBOARD -> COMPLETED
"""
from app.models.project import VideoProjectState, ProjectStage
from app.graph.workflow import run_workflow


def test_workflow_end_to_end_with_storyboard():
    """Full Phase 2 pipeline runs to COMPLETED with storyboard populated."""
    project_id = "test-storyboard-graph-01"
    user_request = "Explain how stars are formed"
    state = VideoProjectState(project_id=project_id, user_request=user_request)

    initial_graph_state = {
        "project_id": project_id,
        "user_request": user_request,
        "state_object": state
    }

    final_output = run_workflow(initial_graph_state, is_testing=True)
    final_state: VideoProjectState = final_output["state_object"]

    # Pipeline must complete successfully
    assert final_state.current_stage == ProjectStage.COMPLETED

    # All Phase 1 stages present
    assert final_state.research is not None
    assert final_state.plan is not None
    assert final_state.script is not None

    # Phase 2: storyboard present
    assert final_state.storyboard is not None

    # Storyboard scenes must match script scenes
    script_ids = {s.scene_id for s in final_state.script.scenes}
    board_ids = {s.scene_id for s in final_state.storyboard.scenes}
    assert script_ids == board_ids

    # total_duration is derived from scenes (Python-computed, not LLM)
    expected_duration = sum(s.duration for s in final_state.storyboard.scenes)
    assert final_state.storyboard.total_duration == expected_duration

    # project_id is set on storyboard
    assert final_state.storyboard.project_id == project_id


def test_workflow_execution_metadata_includes_storyboard():
    """Execution metadata must contain a STORYBOARD entry."""
    project_id = "test-storyboard-meta-01"
    state = VideoProjectState(project_id=project_id, user_request="Explain photosynthesis")

    final_output = run_workflow(
        {"project_id": project_id, "user_request": "Explain photosynthesis", "state_object": state},
        is_testing=True
    )
    final_state: VideoProjectState = final_output["state_object"]

    stages = [m.stage for m in final_state.execution_metadata]
    assert "storyboard" in stages

    # All four agent stages should be recorded
    assert "research" in stages
    assert "planning" in stages
    assert "script" in stages
    assert "storyboard" in stages


def test_workflow_has_no_errors_on_clean_run():
    """A successful Phase 2 run should produce zero errors."""
    project_id = "test-storyboard-err-01"
    state = VideoProjectState(project_id=project_id, user_request="Explain gravity")

    final_output = run_workflow(
        {"project_id": project_id, "user_request": "Explain gravity", "state_object": state},
        is_testing=True
    )
    final_state: VideoProjectState = final_output["state_object"]

    assert len(final_state.errors) == 0
