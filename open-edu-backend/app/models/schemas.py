import uuid
from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from typing_extensions import Annotated

ResourceType = Literal["document", "video", "article", "course"]
Difficulty = Literal["beginner", "intermediate", "advanced"]
Subject = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
Term = Annotated[str, StringConstraints(max_length=100)]


class SearchFilters(BaseModel):
    license_types: Optional[List[Term]] = Field(
        None,
        max_length=20,
        description="'CC-BY' matches every version of that licence, 'CC-BY-4.0' only that one",
    )
    resource_types: Optional[List[ResourceType]] = Field(None, max_length=10)
    difficulty_levels: Optional[List[Difficulty]] = Field(None, max_length=3)
    languages: Optional[List[Term]] = Field(None, max_length=20)
    source_platforms: Optional[List[Term]] = Field(None, max_length=20)
    max_results: int = Field(10, ge=1, le=100)


class SearchRequest(BaseModel):
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    filters: SearchFilters = Field(default_factory=SearchFilters)


class License(BaseModel):
    type: str
    url: Optional[str] = None
    attribution: str


class ResourceOut(BaseModel):
    id: uuid.UUID
    title: str
    type: ResourceType
    url: str
    description: str
    license: License
    source: str
    authors: List[str]
    tags: List[str]
    subject_areas: List[str]
    difficulty_level: Optional[Difficulty]
    language: str
    published_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime


class SearchHit(ResourceOut):
    relevance_score: float = Field(description="Cosine similarity of the best matching passage")
    snippet: str = Field(description="The passage that matched")


class SearchResponse(BaseModel):
    query: str
    results: List[SearchHit]
    total_results: int
    processing_time_ms: int
    cached: bool = False


class SegmentOut(BaseModel):
    text: str
    start: float
    end: float
    confidence: float


class TranscriptOut(BaseModel):
    text: str
    language: str
    duration: float
    confidence: float
    segments: List[SegmentOut]


class ConceptOut(BaseModel):
    term: str
    category: str
    relevance: float


class AnalyzeResponse(BaseModel):
    transcript: TranscriptOut
    concepts: List[ConceptOut]
    recommendations: List[SearchHit]
    processing_time_ms: int


class HarvestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: Term
    subjects: List[Subject] = Field(min_length=1, max_length=20)
    max_per_subject: int = Field(10, ge=1, le=50)

    @field_validator("subjects")
    @classmethod
    def unique(cls, value):
        return list(dict.fromkeys(value))


class HarvestJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source: str
    subjects: List[str]
    status: Literal["queued", "running", "completed", "failed"]
    resources_found: int
    resources_saved: int
    errors: List[str]
    duration_seconds: Optional[float]
    created_at: datetime
    completed_at: Optional[datetime]
