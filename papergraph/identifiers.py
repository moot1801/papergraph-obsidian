from __future__ import annotations

import hashlib
import re
from pathlib import Path
from urllib.parse import unquote


DOI_RE = re.compile(r"10\.\d{4,9}/[-._;()/:A-Z0-9]+", re.IGNORECASE)
ARXIV_RE = re.compile(
    r"(?:arxiv\s*:\s*|arxiv\.org/(?:abs|pdf)/)?"
    r"((?:\d{4}\.\d{4,5})|(?:[a-z-]+(?:\.[A-Z]{2})?/\d{7}))"
    r"(?:v\d+)?(?:\.pdf)?",
    re.IGNORECASE,
)


def normalize_doi(value: str) -> str:
    text = unquote(value.strip())
    text = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", text, flags=re.I)
    text = re.sub(r"^doi\s*:\s*", "", text, flags=re.I)
    match = DOI_RE.search(text)
    if not match:
        raise ValueError(f"유효한 DOI가 아닙니다: {value}")
    return match.group(0).rstrip(".,;)]}").lower()


def normalize_arxiv(value: str) -> str:
    match = ARXIV_RE.search(value.strip())
    if not match:
        raise ValueError(f"유효한 arXiv ID가 아닙니다: {value}")
    return match.group(1).lower()


def canonical_id(
    doi: str | None = None,
    arxiv: str | None = None,
    semantic_scholar_id: str | None = None,
) -> str:
    if doi:
        return f"doi:{normalize_doi(doi)}"
    if arxiv:
        return f"arxiv:{normalize_arxiv(arxiv)}"
    if semantic_scholar_id:
        return f"s2:{semantic_scholar_id.strip()}"
    raise ValueError("canonical ID를 만들 식별자가 없습니다.")


def extract_identifiers(text: str) -> tuple[str | None, str | None]:
    doi_match = DOI_RE.search(text)
    arxiv_match = ARXIV_RE.search(text)
    doi = normalize_doi(doi_match.group(0)) if doi_match else None
    arxiv = normalize_arxiv(arxiv_match.group(0)) if arxiv_match else None
    return doi, arxiv


def classify_input(value: str) -> tuple[str, str]:
    path = Path(value).expanduser()
    if path.suffix.lower() == ".pdf" and path.exists():
        return "pdf", str(path.resolve())
    try:
        return "doi", normalize_doi(value)
    except ValueError:
        pass
    try:
        return "arxiv", normalize_arxiv(value)
    except ValueError:
        return "title", value.strip()


def identifier_keys(paper: dict[str, object]) -> list[str]:
    keys: list[str] = []
    if paper.get("doi"):
        keys.append(f"doi:{normalize_doi(str(paper['doi']))}")
    if paper.get("arxiv"):
        keys.append(f"arxiv:{normalize_arxiv(str(paper['arxiv']))}")
    if paper.get("semantic_scholar_id"):
        keys.append(f"s2:{str(paper['semantic_scholar_id']).strip()}")
    return keys


def canonical_key(value: str) -> str:
    kind, _, raw = value.partition(":")
    slug = re.sub(r"[^a-z0-9]+", "-", raw.lower()).strip("-")[:48]
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:10]
    return f"{kind}-{slug}-{digest}"


def safe_title(value: str) -> str:
    title = re.sub(r'[/\\:*?"<>|#^[\]]+', " ", value)
    title = re.sub(r"\s+", " ", title).strip().rstrip(".")
    return (title or "Untitled paper")[:140].rstrip()
