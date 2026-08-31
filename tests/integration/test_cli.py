"""
Integration tests for OpenStudio CLI (--json and default output modes)
"""
import json
import pytest
from app.models.project import ProjectConfig, ProjectStage
from main import run_pipeline


def test_cli_json_mode_output(capsys, tmp_path):
    """
    Verifies that run_pipeline with output_json=True:
    1. Produces valid JSON
    2. Output can be parsed with json.loads()
    3. Parsed JSON contains research, plan, script, storyboard
    4. storyboard is not None
    5. storyboard contains at least one scene
    6. Script scene IDs exactly match Storyboard scene IDs
    """
    db_file = tmp_path / "test_cli.db"
    config = ProjectConfig(sqlite_db_path=str(db_file))

    state = run_pipeline(
        user_request="Explain how AI will revolutionize the era",
        config=config,
        is_testing=True,
        output_json=True
    )

    captured = capsys.readouterr()
    stdout_text = captured.out.strip()

    # 1. Output must not contain human-readable Markdown headings/banners
    assert "WORKFLOW COMPLETE" not in stdout_text
    assert "FINAL GENERATED SCRIPT" not in stdout_text
    assert "STORYBOARD" not in stdout_text

    # 2. Output can be parsed with json.loads()
    data = json.loads(stdout_text)

    # 3. Parsed JSON contains project_id, user_request, research, plan, script, storyboard, execution_metadata, errors
    assert "project_id" in data
    assert "user_request" in data
    assert "research" in data
    assert "plan" in data
    assert "script" in data
    assert "storyboard" in data
    assert "execution_metadata" in data
    assert "errors" in data

    # 4. storyboard is not None
    assert data["storyboard"] is not None

    # 5. storyboard contains at least one scene
    storyboard_scenes = data["storyboard"]["scenes"]
    assert len(storyboard_scenes) >= 1

    # 6. Script scene IDs exactly match Storyboard scene IDs
    script_scene_ids = [s["scene_id"] for s in data["script"]["scenes"]]
    storyboard_scene_ids = [s["scene_id"] for s in storyboard_scenes]
    assert script_scene_ids == storyboard_scene_ids


def test_cli_default_mode_output(capsys, tmp_path):
    """
    Verifies that default mode (output_json=False) produces human-readable text.
    """
    db_file = tmp_path / "test_cli_default.db"
    config = ProjectConfig(sqlite_db_path=str(db_file))

    state = run_pipeline(
        user_request="Explain quantum computing",
        config=config,
        is_testing=True,
        output_json=False
    )

    captured = capsys.readouterr()
    stdout_text = captured.out.strip()

    # Human-readable banners and sections must be present
    assert "OpenStudio Agentic Core" in stdout_text
    assert "WORKFLOW COMPLETE" in stdout_text
    assert "FINAL GENERATED SCRIPT" in stdout_text
    assert "STORYBOARD" in stdout_text
