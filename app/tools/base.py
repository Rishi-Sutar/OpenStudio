"""
Base Tool Interface for OpenStudio
"""
from abc import ABC, abstractmethod
from typing import List, Dict, Any
from pydantic import BaseModel, Field

class BaseTool(ABC, BaseModel):
    name: str = Field(..., description="Unique tool name")
    description: str = Field(..., description="Tool description for agent selection")
    capabilities: List[str] = Field(default_factory=list, description="Capabilities provided by this tool, e.g., 'research', 'web_search'")

    @abstractmethod
    def execute(self, **kwargs: Any) -> Dict[str, Any]:
        """Execute tool logic and return structured dictionary result."""
        pass
