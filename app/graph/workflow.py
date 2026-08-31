"""
LangGraph Workflow Assembly Module
"""
import uuid
import logging
from typing import Dict, Any, Optional
from langgraph.graph import StateGraph, END, START
from langgraph.checkpoint.memory import MemorySaver

from app.graph.state import GraphState
from app.graph.routing import route_supervisor
from app.agents.supervisor import SupervisorAgent
from app.agents.researcher import ResearchAgent
from app.agents.planner import PlanningAgent
from app.agents.script_writer import ScriptAgent
from app.agents.storyboard import StoryboardAgent
from app.models.project import VideoProjectState

logger = logging.getLogger(__name__)

def supervisor_node(state: GraphState, is_testing: bool = False) -> Dict[str, Any]:
    agent = SupervisorAgent()
    updated_state = agent.execute(state["state_object"], is_testing=is_testing)
    return {"state_object": updated_state}

def research_node(state: GraphState, is_testing: bool = False) -> Dict[str, Any]:
    agent = ResearchAgent()
    updated_state = agent.execute(state["state_object"], is_testing=is_testing)
    return {"state_object": updated_state}

def planning_node(state: GraphState, is_testing: bool = False) -> Dict[str, Any]:
    agent = PlanningAgent()
    updated_state = agent.execute(state["state_object"], is_testing=is_testing)
    return {"state_object": updated_state}

def script_node(state: GraphState, is_testing: bool = False) -> Dict[str, Any]:
    agent = ScriptAgent()
    updated_state = agent.execute(state["state_object"], is_testing=is_testing)
    return {"state_object": updated_state}

def storyboard_node(state: GraphState, is_testing: bool = False) -> Dict[str, Any]:
    agent = StoryboardAgent()
    updated_state = agent.execute(state["state_object"], is_testing=is_testing)
    return {"state_object": updated_state}

def build_workflow(checkpointer: Optional[Any] = None, is_testing: bool = False) -> Any:
    """
    Constructs and compiles the StateGraph for OpenStudio Phase 2.
    Pipeline: Supervisor -> Research -> Planning -> Script -> Storyboard -> END
    """
    builder = StateGraph(GraphState)

    # Node wrappers passing is_testing flag
    def sup_wrapper(s: GraphState): return supervisor_node(s, is_testing=is_testing)
    def res_wrapper(s: GraphState): return research_node(s, is_testing=is_testing)
    def plan_wrapper(s: GraphState): return planning_node(s, is_testing=is_testing)
    def scr_wrapper(s: GraphState): return script_node(s, is_testing=is_testing)
    def stb_wrapper(s: GraphState): return storyboard_node(s, is_testing=is_testing)

    # Add Nodes
    builder.add_node("supervisor", sup_wrapper)
    builder.add_node("research", res_wrapper)
    builder.add_node("planning", plan_wrapper)
    builder.add_node("script", scr_wrapper)
    builder.add_node("storyboard", stb_wrapper)

    # Add Edges
    builder.add_edge(START, "supervisor")

    builder.add_conditional_edges(
        "supervisor",
        route_supervisor,
        {
            "research": "research",
            "planning": "planning",
            "script": "script",
            "storyboard": "storyboard",
            "end": END
        }
    )

    # Return loop to supervisor after each agent stage
    builder.add_edge("research", "supervisor")
    builder.add_edge("planning", "supervisor")
    builder.add_edge("script", "supervisor")
    builder.add_edge("storyboard", "supervisor")

    memory = checkpointer if checkpointer is not None else MemorySaver()
    return builder.compile(checkpointer=memory)


def run_workflow(initial_state: Dict[str, Any], is_testing: bool = False) -> Dict[str, Any]:
    """
    Build and invoke the workflow with a guaranteed thread_id for MemorySaver checkpointing.
    """
    workflow = build_workflow(is_testing=is_testing)
    thread_id = initial_state.get("project_id", str(uuid.uuid4()))
    config = {"configurable": {"thread_id": thread_id}}
    return workflow.invoke(initial_state, config=config)
