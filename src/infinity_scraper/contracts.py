"""Shared task and result contracts for coordinating extraction engines."""

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, HttpUrl

from infinity_scraper.config import DEFAULT_MAX_CHARS, DEFAULT_TIMEOUT


class EngineName(str, Enum):
    INFINITY_HTTP = "infinity_http"
    INFINITY_BROWSER = "infinity_browser"
    INFINITY_DOCUMENT = "infinity_document"
    SPECTRA_CHROME = "spectra_chrome"


class ExtractionTask(BaseModel):
    url: HttpUrl
    intent: str = "extract"
    preferred_engine: Optional[EngineName] = None
    session_id: Optional[str] = None
    max_chars: int = Field(default=DEFAULT_MAX_CHARS, ge=1, le=1_000_000)
    timeout_seconds: float = Field(default=DEFAULT_TIMEOUT, gt=0, le=300)
    include_network: bool = False
    metadata: Dict[str, Any] = Field(default_factory=dict)


class AttemptRecord(BaseModel):
    engine: EngineName
    status: str
    reason: Optional[str] = None
    detail: Optional[str] = None


class ExtractionFailure(BaseModel):
    category: str
    message: str
    retryable: bool = False
    suggested_engine: Optional[EngineName] = None


class UnifiedExtractionResult(BaseModel):
    url: str
    title: str = ""
    content: str = ""
    structured_data: Dict[str, Any] = Field(default_factory=dict)
    tables: List[Dict[str, Any]] = Field(default_factory=list)
    links: List[Dict[str, Any]] = Field(default_factory=list)
    images: List[Dict[str, Any]] = Field(default_factory=list)
    network_data: List[Dict[str, Any]] = Field(default_factory=list)
    engine_used: Optional[EngineName] = None
    attempts: List[AttemptRecord] = Field(default_factory=list)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    partial: bool = False
    failure: Optional[ExtractionFailure] = None

    @classmethod
    def from_infinity_result(cls, result: Any) -> "UnifiedExtractionResult":
        """Normalize the existing Infinity ``ExtractionResult`` object."""
        return cls(
            url=result.url,
            title=result.title,
            content=result.content_markdown or result.content_text,
            structured_data=result.structured_data,
            tables=result.tables,
            links=result.links,
            images=result.images,
            # Existing results do not identify which internal engine ran.
            engine_used=None,
            confidence=0.0,
            partial=not bool(result.content_markdown or result.content_text),
            failure=(
                ExtractionFailure(category="empty_content", message="The page returned no extractable text.", suggested_engine=EngineName.SPECTRA_CHROME)
                if not (result.content_markdown or result.content_text)
                else None
            ),
        )
