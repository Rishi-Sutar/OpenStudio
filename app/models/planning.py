"""
Planning Agent Data Models
"""
from typing import List
from pydantic import BaseModel, Field

class ScenePlan(BaseModel):
    scene_id: int
    purpose: str
    estimated_duration: float = Field(description="Duration in seconds")
    target_word_count: int = Field(default=0, description="Derived by Python: largest-remainder budget based on wpm")
    visual_goal: str
    narration_goal: str
    required_assets: List[str] = Field(default_factory=list)

class VideoPlan(BaseModel):
    objective: str
    target_audience: str
    estimated_duration: float = Field(description="Total video duration in seconds")
    target_word_count: int = Field(default=0, description="Derived by Python: sum of scene target word counts")
    narrative_structure: str
    scene_count: int
    scenes: List[ScenePlan] = Field(default_factory=list)
    required_visual_types: List[str] = Field(default_factory=list)
    required_audio: List[str] = Field(default_factory=list)
