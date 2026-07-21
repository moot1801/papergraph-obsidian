from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Paper:
    canonical_id: str
    title: str
    authors: list[str] = field(default_factory=list)
    year: int | None = None
    doi: str | None = None
    arxiv: str | None = None
    semantic_scholar_id: str | None = None
    aliases: list[str] = field(default_factory=list)
    status: str = "reference"
    topics: list[str] = field(default_factory=list)
    references: list[str] = field(default_factory=list)
    metadata_sources: list[str] = field(default_factory=list)
    citation_count: int | None = None
    reference_count: int | None = None
    primary_topic: str | None = None
    field_name: str | None = None
    publication_type: str | None = None
    venue: str | None = None
    is_open_access: bool | None = None
    pdf_url: str | None = None
    is_retracted: bool | None = None

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "Paper":
        allowed = cls.__dataclass_fields__
        return cls(**{key: value[key] for key in allowed if key in value})

    def to_dict(self) -> dict[str, Any]:
        return {
            "canonical_id": self.canonical_id,
            "title": self.title,
            "authors": self.authors,
            "year": self.year,
            "doi": self.doi,
            "arxiv": self.arxiv,
            "semantic_scholar_id": self.semantic_scholar_id,
            "aliases": self.aliases,
            "status": self.status,
            "topics": self.topics,
            "references": self.references,
            "metadata_sources": self.metadata_sources,
            "citation_count": self.citation_count,
            "reference_count": self.reference_count,
            "primary_topic": self.primary_topic,
            "field_name": self.field_name,
            "publication_type": self.publication_type,
            "venue": self.venue,
            "is_open_access": self.is_open_access,
            "pdf_url": self.pdf_url,
            "is_retracted": self.is_retracted,
        }
