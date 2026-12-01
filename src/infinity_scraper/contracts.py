"""Shared task and result contracts for coordinating extraction engines."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, HttpUrl, computed_field, field_validator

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
    fields: Dict[str, str] = Field(default_factory=dict, max_length=100, description="Optional output field name to CSS selector map.")
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("fields")
    @classmethod
    def validate_fields(cls, fields: Dict[str, str]) -> Dict[str, str]:
        if any(not name.strip() or not selector.strip() or len(selector) > 2000 for name, selector in fields.items()):
            raise ValueError("Field names and CSS selectors must be non-empty; selectors are limited to 2000 characters.")
        return fields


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
    requested_fields: List[str] = Field(default_factory=list)
    extracted_fields: Dict[str, Any] = Field(default_factory=dict)
    missing_fields: List[str] = Field(default_factory=list)
    retrieved_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    engine_used: Optional[EngineName] = None
    attempts: List[AttemptRecord] = Field(default_factory=list)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    partial: bool = False
    failure: Optional[ExtractionFailure] = None

    @computed_field
    @property
    def quality_summary(self) -> Dict[str, Any]:
        requested = len(self.requested_fields)
        matched = max(0, requested - len(set(self.missing_fields))) if requested else sum(
            value is not None and (not isinstance(value, str) or bool(value.strip()))
            for value in self.extracted_fields.values()
        )
        return {
            "content_chars": len(self.content.strip()),
            "title_present": bool(self.title.strip()),
            "partial": self.partial,
            "requested_fields": requested,
            "matched_fields": matched,
            "missing_fields": len(self.missing_fields),
            "field_coverage": round(matched / requested, 3) if requested else None,
        }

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
