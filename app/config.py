"""
OpenStudio Configuration Module
"""
import os
from typing import Optional
from pydantic import BaseModel, Field
from dotenv import load_dotenv

load_dotenv()

def _clean_env(val: Optional[str]) -> str:
    if not val:
        return ""
    val = val.strip()
    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
        val = val[1:-1].strip()
    return val

class Config(BaseModel):
    llm_provider: str = Field(default_factory=lambda: _clean_env(os.getenv("LLM_PROVIDER", "ollama")))
    llm_model: str = Field(default_factory=lambda: _clean_env(os.getenv("LLM_MODEL", "qwen3")))
    llm_api_key: Optional[str] = Field(default_factory=lambda: _clean_env(os.getenv("LLM_API_KEY", os.getenv("OPENAI_API_KEY", os.getenv("ANTHROPIC_API_KEY", os.getenv("GEMINI_API_KEY", ""))))))
    ollama_base_url: str = Field(default_factory=lambda: _clean_env(os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")))
    sqlite_db_path: str = Field(default_factory=lambda: _clean_env(os.getenv("SQLITE_DB_PATH", "projects/openstudio.db")))
    log_level: str = Field(default_factory=lambda: _clean_env(os.getenv("LOG_LEVEL", "INFO")))
    narration_words_per_minute: int = Field(
        default_factory=lambda: int(_clean_env(os.getenv("NARRATION_WPM", "150")) or "150")
    )

config = Config()

