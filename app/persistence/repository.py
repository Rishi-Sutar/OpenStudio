"""
Abstract Project Repository Interface
"""
from abc import ABC, abstractmethod
from typing import List, Optional, Dict, Any
from app.models.project import VideoProjectState

class ProjectRepository(ABC):

    @abstractmethod
    def save_project(self, state: VideoProjectState) -> None:
        """Persist or update full project state."""
        pass

    @abstractmethod
    def get_project(self, project_id: str) -> Optional[VideoProjectState]:
        """Retrieve project state by ID."""
        pass

    @abstractmethod
    def list_projects(self) -> List[Dict[str, Any]]:
        """List metadata for all persisted projects."""
        pass

    @abstractmethod
    def save_checkpoint(self, project_id: str, stage: str, state: VideoProjectState) -> None:
        """Save stage checkpoint."""
        pass
