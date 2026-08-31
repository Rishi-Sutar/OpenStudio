"""
Base Agent Abstract Class
Handles generic cross-cutting concerns: retries, logging, execution metadata, error wrapping.
"""
import logging
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Dict, Any, Optional

from app.models.project import VideoProjectState, AgentExecutionMetadata, AgentError, ProjectStage

logger = logging.getLogger(__name__)

class BaseAgent(ABC):
    def __init__(self, name: str, stage: ProjectStage, max_retries: int = 2):
        self.name = name
        self.stage = stage
        self.max_retries = max_retries

    def execute(self, state: VideoProjectState, is_testing: bool = False, **kwargs: Any) -> VideoProjectState:
        """
        Executes agent workflow stage with retry mechanism, metadata recording, and structured error handling.
        """
        start_time = datetime.now(timezone.utc).isoformat()
        retry_count = 0
        last_exception: Optional[Exception] = None

        logger.info(f"[{self.name}] Starting execution for stage '{self.stage}' (project_id: {state.project_id})")

        while retry_count <= self.max_retries:
            try:
                # Delegate domain logic execution to subclass implementation
                updated_fields = self._run_stage(state, is_testing=is_testing, **kwargs)
                
                end_time = datetime.now(timezone.utc).isoformat()

                # Record successful metadata execution
                metadata = AgentExecutionMetadata(
                    agent_name=self.name,
                    stage=self.stage.value,
                    start_time=start_time,
                    end_time=end_time,
                    status="SUCCESS",
                    model=state.project_config.llm_model,
                    retry_count=retry_count
                )

                # Mutate state with updated fields and metadata
                for key, val in updated_fields.items():
                    setattr(state, key, val)

                state.execution_metadata.append(metadata)
                # Only advance current_stage to self.stage if the agent didn't
                # explicitly return a different current_stage (e.g., Supervisor
                # returns the *next* stage, not its own registration stage).
                if "current_stage" not in updated_fields:
                    state.current_stage = self.stage
                logger.info(f"[{self.name}] Successfully completed stage '{self.stage}'")
                return state

            except Exception as e:
                last_exception = e
                retry_count += 1
                logger.warning(f"[{self.name}] Attempt {retry_count}/{self.max_retries + 1} failed for stage '{self.stage}': {e}")
                if retry_count <= self.max_retries:
                    import time
                    sleep_time = min(2.0 * retry_count, 10.0)
                    time.sleep(sleep_time)

        # If retries exceeded, record error and update stage status to FAILED
        end_time = datetime.now(timezone.utc).isoformat()
        agent_error = AgentError(
            agent=self.name,
            stage=self.stage.value,
            error_type=type(last_exception).__name__ if last_exception else "UnknownError",
            message=str(last_exception) if last_exception else "Execution failed",
            retryable=False,
            timestamp=end_time
        )

        metadata = AgentExecutionMetadata(
            agent_name=self.name,
            stage=self.stage.value,
            start_time=start_time,
            end_time=end_time,
            status="FAILED",
            model=state.project_config.llm_model,
            error=agent_error,
            retry_count=retry_count - 1
        )

        state.errors.append(agent_error)
        state.execution_metadata.append(metadata)
        state.current_stage = ProjectStage.FAILED
        logger.error(f"[{self.name}] Stage '{self.stage}' failed after {retry_count - 1} retries: {last_exception}")
        return state

    @abstractmethod
    def _run_stage(self, state: VideoProjectState, is_testing: bool = False, **kwargs: Any) -> Dict[str, Any]:
        """Domain-specific stage logic implemented by subclass."""
        pass
