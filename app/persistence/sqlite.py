"""
SQLite Implementation of ProjectRepository
"""
import os
import sqlite3
import json
import logging
from pathlib import Path
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone

from app.persistence.repository import ProjectRepository
from app.models.project import VideoProjectState

logger = logging.getLogger(__name__)

class SQLiteProjectRepository(ProjectRepository):
    def __init__(self, db_path: str = "projects/openstudio.db"):
        self.db_path = db_path
        # Ensure parent folder exists
        db_dir = Path(self.db_path).parent
        if db_dir:
            db_dir.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        """Initialize database schema."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS projects (
                    project_id TEXT PRIMARY KEY,
                    user_request TEXT NOT NULL,
                    current_stage TEXT NOT NULL,
                    state_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS checkpoints (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT NOT NULL,
                    stage TEXT NOT NULL,
                    state_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(project_id)
                )
            """)
            conn.commit()
            logger.info(f"Initialized SQLite database schema at '{self.db_path}'")

    def save_project(self, state: VideoProjectState) -> None:
        now = datetime.now(timezone.utc).isoformat()
        state_json = state.model_dump_json()
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO projects (project_id, user_request, current_stage, state_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(project_id) DO UPDATE SET
                    current_stage = excluded.current_stage,
                    state_json = excluded.state_json,
                    updated_at = excluded.updated_at
            """, (state.project_id, state.user_request, state.current_stage.value, state_json, now, now))
            conn.commit()
            logger.debug(f"Saved project state for '{state.project_id}'")
        finally:
            conn.close()

    def get_project(self, project_id: str) -> Optional[VideoProjectState]:
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT state_json FROM projects WHERE project_id = ?", (project_id,))
            row = cursor.fetchone()
        finally:
            conn.close()
        if row:
            data = json.loads(row["state_json"])
            return VideoProjectState.model_validate(data)
        return None

    def list_projects(self) -> List[Dict[str, Any]]:
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT project_id, user_request, current_stage, created_at, updated_at FROM projects ORDER BY updated_at DESC")
            rows = cursor.fetchall()
        finally:
            conn.close()
        return [dict(r) for r in rows]

    def save_checkpoint(self, project_id: str, stage: str, state: VideoProjectState) -> None:
        now = datetime.now(timezone.utc).isoformat()
        state_json = state.model_dump_json()
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO checkpoints (project_id, stage, state_json, created_at)
                VALUES (?, ?, ?, ?)
            """, (project_id, stage, state_json, now))
            conn.commit()
            logger.debug(f"Saved checkpoint stage '{stage}' for project '{project_id}'")
        finally:
            conn.close()

