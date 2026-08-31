"""
Research Agent Data Models
"""
from typing import List
from pydantic import BaseModel, Field

class ResearchSource(BaseModel):
    title: str
    url: str
    source_type: str = "wikipedia"
    publisher: str = "Wikipedia"
    retrieved_at: str
    relevance: str = ""

class ResearchFact(BaseModel):
    claim: str
    sources: List[str] = Field(default_factory=list, description="Titles or URLs of sources supporting this claim")
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)

class ResearchResult(BaseModel):
    topic: str
    summary: str
    facts: List[ResearchFact] = Field(default_factory=list)
    key_points: List[str] = Field(default_factory=list)
    audience_questions: List[str] = Field(default_factory=list)
    visual_ideas: List[str] = Field(default_factory=list)
    sources: List[ResearchSource] = Field(default_factory=list)
