"""
Tests for LangGraph StateGraph Workflow
"""
from app.models.project import VideoProjectState, ProjectStage
from app.graph.workflow import run_workflow

def test_workflow_end_to_end():
    project_id = "test-graph-01"
    user_request = "Explain how solar panels work"
    state = VideoProjectState(project_id=project_id, user_request=user_request)

    initial_graph_state = {
        "project_id": project_id,
        "user_request": user_request,
        "state_object": state
    }

    final_output = run_workflow(initial_graph_state, is_testing=True)
    final_state: VideoProjectState = final_output["state_object"]

    assert final_state.current_stage == ProjectStage.COMPLETED
    assert final_state.research is not None
    assert final_state.plan is not None
    assert final_state.script is not None
    assert len(final_state.execution_metadata) >= 4
