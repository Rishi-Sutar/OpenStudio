"""
Tests for SQLite ProjectRepository Persistence
"""
import os
import tempfile
from app.models.project import VideoProjectState, ProjectStage
from app.persistence.sqlite import SQLiteProjectRepository

def test_sqlite_repository_crud():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        db_path = os.path.join(tmpdir, "test_openstudio.db")
        repo = SQLiteProjectRepository(db_path=db_path)

        state = VideoProjectState(project_id="test-p1", user_request="Explain neural networks")
        repo.save_project(state)

        retrieved = repo.get_project("test-p1")
        assert retrieved is not None
        assert retrieved.project_id == "test-p1"
        assert retrieved.user_request == "Explain neural networks"
        assert retrieved.current_stage == ProjectStage.INIT

        # Update state and save
        state.current_stage = ProjectStage.RESEARCH
        repo.save_project(state)

        updated = repo.get_project("test-p1")
        assert updated.current_stage == ProjectStage.RESEARCH

        # Check listing
        projects = repo.list_projects()
        assert len(projects) == 1
        assert projects[0]["project_id"] == "test-p1"

        # Check checkpoint saving
        repo.save_checkpoint("test-p1", "research", state)
