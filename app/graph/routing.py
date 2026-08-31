"""
LangGraph Edge Routing Functions
"""
from app.graph.state import GraphState
from app.models.project import ProjectStage

def route_supervisor(state: GraphState) -> str:
    """
    Evaluates current stage from state_object and routes to next node.
    Routing: research -> planning -> script -> storyboard -> end
    """
    proj_state = state["state_object"]
    current_stage = proj_state.current_stage

    if current_stage == ProjectStage.FAILED:
        return "end"

    if current_stage == ProjectStage.RESEARCH:
        return "research"
    elif current_stage == ProjectStage.PLANNING:
        return "planning"
    elif current_stage == ProjectStage.SCRIPT:
        return "script"
    elif current_stage == ProjectStage.STORYBOARD:
        return "storyboard"
    elif current_stage == ProjectStage.COMPLETED:
        return "end"

    # Fallback: route based on what state fields are still missing
    if proj_state.research is None:
        return "research"
    elif proj_state.plan is None:
        return "planning"
    elif proj_state.script is None:
        return "script"
    elif proj_state.storyboard is None:
        return "storyboard"

    return "end"
