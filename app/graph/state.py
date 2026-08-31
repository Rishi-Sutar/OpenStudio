"""
LangGraph State Definition
"""
from typing import TypedDict, List, Optional, Dict, Any
from app.models.project import VideoProjectState

class GraphState(TypedDict):
    project_id: str
    user_request: str
    state_object: VideoProjectState
