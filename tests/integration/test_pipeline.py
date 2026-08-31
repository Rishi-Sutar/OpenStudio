"""
End-to-End Integration Pipeline Test
"""
import os
import tempfile
from app.models.project import ProjectConfig, ProjectStage
from main import run_pipeline

def test_full_pipeline_mock_execution():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        db_path = os.path.join(tmpdir, "integration_test.db")
        config = ProjectConfig(sqlite_db_path=db_path)

        final_state = run_pipeline(
            user_request="Explain how black holes form",
            config=config,
            is_testing=True
        )

        assert final_state.current_stage == ProjectStage.COMPLETED
        assert final_state.research is not None
        assert final_state.plan is not None
        assert final_state.script is not None
        assert final_state.script.total_word_count > 0     # Python-derived
        assert final_state.script.total_duration > 0       # Python-derived
        assert len(final_state.errors) == 0

