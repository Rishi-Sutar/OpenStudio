"""
Project State and Workflow Models
"""
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field

from app.models.research import ResearchResult
from app.models.planning import VideoPlan
from app.models.script import Script
from app.models.storyboard import Storyboard

class ProjectStage(str, Enum):
    INIT = "init"
    RESEARCH = "research"
    PLANNING = "planning"
    SCRIPT = "script"
    STORYBOARD = "storyboard"
    COMPLETED = "completed"
    FAILED = "failed"

class AgentError(BaseModel):
    agent: str
    stage: str
    error_type: str
    message: str
    retryable: bool = True
    timestamp: str

class AgentExecutionMetadata(BaseModel):
    agent_name: str
    stage: str
    start_time: str
    end_time: str
    status: str
    model: str
    error: Optional[AgentError] = None
    retry_count: int = 0

from app.config import config as global_config

class ProjectConfig(BaseModel):
    llm_provider: str = Field(default_factory=lambda: global_config.llm_provider)
    llm_model: str = Field(default_factory=lambda: global_config.llm_model)
    ollama_base_url: str = Field(default_factory=lambda: global_config.ollama_base_url)
    sqlite_db_path: str = Field(default_factory=lambda: global_config.sqlite_db_path)
    narration_words_per_minute: int = Field(
        default_factory=lambda: global_config.narration_words_per_minute
    )


class VideoProjectState(BaseModel):
    project_id: str
    user_request: str
    project_config: ProjectConfig = Field(default_factory=ProjectConfig)
    current_stage: ProjectStage = ProjectStage.INIT
    research: Optional[ResearchResult] = None
    plan: Optional[VideoPlan] = None
    script: Optional[Script] = None
    storyboard: Optional[Storyboard] = None
    execution_metadata: List[AgentExecutionMetadata] = Field(default_factory=list)
    errors: List[AgentError] = Field(default_factory=list)
