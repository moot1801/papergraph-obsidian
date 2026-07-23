from __future__ import annotations

import hashlib
import html
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

from .credentials import resolve_api_key
from .identifiers import canonical_id, normalize_arxiv, normalize_doi
from .model import Paper
from .schema import (
    STATUS_PRIORITY,
    identity_keys as document_identity_keys,
    make_document,
    reference_collection,
)


S2_BASE = "https://api.semanticscholar.org/graph/v1"
CROSSREF_BASE = "https://api.crossref.org/works"
OPENALEX_BASE = "https://api.openalex.org"


class ProviderError(RuntimeError):
    pass


class RateLimitError(ProviderError):
    pass


def _safe_url(url: str) -> str:
    parts = urlsplit(url)
    query = urlencode(
        [
            (key, "***" if key.lower() in {"api_key", "key", "token"} else value)
            for key, value in parse_qsl(parts.query, keep_blank_values=True)
        ]
    )
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, parts.fragment))


def _retry_after_seconds(headers: Any) -> float | None:
    if not headers:
        return None
    value = headers.get("Retry-After")
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        try:
            target = parsedate_to_datetime(str(value))
            if target.tzinfo is None:
                target = target.replace(tzinfo=timezone.utc)
            return max(0.0, (target - datetime.now(timezone.utc)).total_seconds())
        except (TypeError, ValueError, OverflowError):
            return None


class JsonClient:
    def __init__(self, cache_dir: Path, offline: bool = False):
        self.cache_dir = cache_dir
        self.offline = offline
        self._last_request_at: dict[str, float] = {}

    def _cache_path(self, url: str) -> Path:
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{digest}.json"

    def _pace(self, key: str | None, min_interval: float) -> None:
        if not key or min_interval <= 0:
            return
        previous = self._last_request_at.get(key)
        if previous is not None:
            remaining = min_interval - (time.monotonic() - previous)
            if remaining > 0:
                time.sleep(remaining)
        self._last_request_at[key] = time.monotonic()

    def get(
        self,
        url: str,
        headers: dict[str, str] | None = None,
        *,
        rate_limit_key: str | None = None,
        min_interval: float = 0.0,
    ) -> Any:
        cache_path = self._cache_path(url)
        if cache_path.exists():
            return json.loads(cache_path.read_text(encoding="utf-8"))
        safe_url = _safe_url(url)
        if self.offline:
            raise ProviderError(f"오프라인 캐시에 없는 요청입니다: {safe_url}")
        request = Request(url, headers=headers or {})
        last_error: Exception | None = None
        for attempt in range(4):
            self._pace(rate_limit_key, min_interval)
            try:
                with urlopen(request, timeout=30) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                cache_path.parent.mkdir(parents=True, exist_ok=True)
                cache_path.write_text(
                    json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
                return payload
            except HTTPError as error:
                last_error = error
                if error.code == 404:
                    raise ProviderError(f"조회 결과 없음: {safe_url}") from error
                if error.code == 429:
                    retry_after = _retry_after_seconds(error.headers)
                    if retry_after is not None and retry_after > 60:
                        raise RateLimitError(
                            "API 호출 제한(HTTP 429). 서버가 "
                            f"약 {retry_after:.0f}초 후 재시도를 요청했습니다."
                        ) from error
                    if attempt == 3:
                        raise RateLimitError(
                            "API 호출 제한(HTTP 429). 허용된 재시도 횟수를 "
                            "초과했습니다. 나중에 다시 실행하세요."
                        ) from error
                    delay = retry_after if retry_after is not None else 2 ** (attempt + 1)
                    print(
                        "API 호출 제한(HTTP 429): "
                        f"{delay:.1f}초 후 재시도합니다 ({attempt + 1}/3).",
                        file=sys.stderr,
                    )
                    time.sleep(delay)
                    continue
                if error.code not in {429, 500, 502, 503, 504}:
                    raise ProviderError(
                        f"API 오류 HTTP {error.code}: {safe_url}"
                    ) from error
            except (URLError, TimeoutError) as error:
                last_error = error
            if attempt < 3:
                time.sleep(2**attempt)
        raise ProviderError(f"API 요청 실패: {safe_url}: {last_error}")

    def get_cached(self, url: str) -> Any | None:
        cache_path = self._cache_path(url)
        if not cache_path.exists():
            return None
        return json.loads(cache_path.read_text(encoding="utf-8"))


def _author_names(values: list[dict[str, Any]] | None) -> list[str]:
    result: list[str] = []
    for value in values or []:
        if value.get("name"):
            result.append(_clean_text(str(value["name"])))
            continue
        name = " ".join(
            part for part in [value.get("given"), value.get("family")] if part
        )
        if name:
            result.append(_clean_text(name))
    return result


def _clean_text(value: str) -> str:
    text = html.unescape(value)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _paper_from_s2(value: dict[str, Any], status: str = "reference") -> Paper:
    external = value.get("externalIds") or {}
    doi = external.get("DOI")
    arxiv = external.get("ArXiv")
    s2_id = value.get("paperId")
    if doi:
        doi = normalize_doi(str(doi))
    if arxiv:
        arxiv = normalize_arxiv(str(arxiv))
    publication_types = value.get("publicationTypes") or []
    fields_of_study = value.get("fieldsOfStudy") or []
    open_access_pdf = value.get("openAccessPdf") or {}
    return Paper(
        canonical_id=canonical_id(doi, arxiv, str(s2_id) if s2_id else None),
        title=_clean_text(str(value.get("title") or "Untitled paper")),
        authors=_author_names(value.get("authors")),
        year=value.get("year"),
        doi=doi,
        arxiv=arxiv,
        semantic_scholar_id=str(s2_id) if s2_id else None,
        status=status,
        metadata_sources=["semantic-scholar"],
        citation_count=value.get("citationCount"),
        reference_count=value.get("referenceCount"),
        field_name=str(fields_of_study[0]) if fields_of_study else None,
        publication_type=(
            str(publication_types[0]) if publication_types else None
        ),
        venue=_clean_text(str(value.get("venue"))) if value.get("venue") else None,
        is_open_access=value.get("isOpenAccess"),
        pdf_url=(
            str(open_access_pdf.get("url")) if open_access_pdf.get("url") else None
        ),
    )


class SemanticScholar:
    fields = (
        "title,year,authors,externalIds,citationCount,referenceCount,"
        "publicationTypes,venue,isOpenAccess,openAccessPdf,fieldsOfStudy"
    )

    def __init__(self, client: JsonClient, api_key: str | None = None):
        self.client = client
        self.api_key = api_key if api_key is not None else resolve_api_key(
            "semantic-scholar"
        )

    def _get(self, url: str) -> Any:
        return self.client.get(
            url,
            self.headers,
            rate_limit_key="semantic-scholar",
            min_interval=1.0,
        )

    @property
    def headers(self) -> dict[str, str]:
        headers = {"User-Agent": "papergraph/0.1"}
        if self.api_key:
            headers["x-api-key"] = self.api_key
        return headers

    def lookup(self, kind: str, value: str, status: str = "reference") -> Paper:
        url = self._lookup_url(kind, value)
        return _paper_from_s2(self._get(url), status=status)

    def lookup_cached(
        self, kind: str, value: str, status: str = "reference"
    ) -> Paper | None:
        payload = self.client.get_cached(self._lookup_url(kind, value))
        return _paper_from_s2(payload, status=status) if payload else None

    def _lookup_url(self, kind: str, value: str) -> str:
        prefix = {"doi": "DOI", "arxiv": "ARXIV", "s2": ""}[kind]
        paper_id = f"{prefix}:{value}" if prefix else value
        return (
            f"{S2_BASE}/paper/{quote(paper_id, safe='')}?"
            f"{urlencode({'fields': self.fields})}"
        )

    def search(self, title: str, limit: int = 10) -> list[Paper]:
        query = urlencode(
            {"query": title, "limit": limit, "fields": self.fields}
        )
        payload = self._get(f"{S2_BASE}/paper/search?{query}")
        if not isinstance(payload, dict) or payload.get("data") is None:
            raise ProviderError(
                "Semantic Scholar 검색 결과를 제공받지 못했습니다."
            )
        data = payload["data"]
        if not isinstance(data, list):
            raise ProviderError(
                "Semantic Scholar 검색 응답의 data가 배열이 아닙니다."
            )
        papers: list[Paper] = []
        for value in data:
            try:
                papers.append(_paper_from_s2(value))
            except ValueError:
                continue
        return papers

    def references(self, paper: Paper) -> list[Paper]:
        url = self._references_url(paper)
        if not url:
            return []
        return self._references_from_payload(self._get(url))

    def references_cached(self, paper: Paper) -> list[Paper] | None:
        url = self._references_url(paper)
        if not url:
            return []
        payload = self.client.get_cached(url)
        return self._references_from_payload(payload) if payload else None

    def _references_url(self, paper: Paper) -> str | None:
        if paper.semantic_scholar_id:
            paper_id = paper.semantic_scholar_id
        elif paper.doi:
            paper_id = f"DOI:{paper.doi}"
        elif paper.arxiv:
            paper_id = f"ARXIV:{paper.arxiv}"
        else:
            return None
        query = urlencode({"fields": self.fields, "limit": 1000})
        return (
            f"{S2_BASE}/paper/{quote(paper_id, safe='')}/references?{query}"
        )

    def _references_from_payload(self, payload: dict[str, Any]) -> list[Paper]:
        if not isinstance(payload, dict):
            raise ProviderError(
                "Semantic Scholar references 응답이 객체가 아닙니다."
            )
        data = payload.get("data")
        if data is None:
            citing_paper = payload.get("citingPaperInfo") or {}
            title = _clean_text(str(citing_paper.get("title") or "Unknown"))
            open_access_pdf = citing_paper.get("openAccessPdf") or {}
            disclaimer = str(open_access_pdf.get("disclaimer") or "").lower()
            reason = ""
            if "elided by the publisher" in disclaimer and "references" in disclaimer:
                reason = " 출판사 정책에 따라 references 필드가 제외되었습니다."
            raise ProviderError(
                f"Semantic Scholar가 references를 제공하지 않았습니다 "
                f"({title}).{reason}"
            )
        if not isinstance(data, list):
            raise ProviderError(
                "Semantic Scholar references 응답의 data가 배열이 아닙니다."
            )
        papers: list[Paper] = []
        for item in data:
            value = item.get("citedPaper")
            if not value:
                continue
            try:
                papers.append(_paper_from_s2(value))
            except ValueError:
                continue
        return papers


class Crossref:
    def __init__(self, client: JsonClient):
        self.client = client

    @property
    def headers(self) -> dict[str, str]:
        mailto = os.environ.get("CROSSREF_MAILTO", "")
        suffix = f" mailto:{mailto}" if mailto else ""
        return {"User-Agent": f"papergraph/0.1 ({suffix.strip()})"}

    def lookup(self, doi: str) -> tuple[Paper, list[dict[str, Any]]]:
        url = f"{CROSSREF_BASE}/{quote(normalize_doi(doi), safe='')}"
        value = self.client.get(url, self.headers).get("message", {})
        titles = value.get("title") or []
        issued = (
            value.get("published-print")
            or value.get("published-online")
            or value.get("issued")
            or {}
        )
        parts = issued.get("date-parts") or []
        year = parts[0][0] if parts and parts[0] else None
        paper = Paper(
            canonical_id=f"doi:{normalize_doi(doi)}",
            title=_clean_text(str(titles[0])) if titles else "Untitled paper",
            authors=_author_names(value.get("author")),
            year=year,
            doi=normalize_doi(doi),
            status="reference",
            metadata_sources=["crossref"],
        )
        return paper, value.get("reference") or []


class Providers:
    def __init__(self, cache_dir: Path, offline: bool = False):
        client = JsonClient(cache_dir, offline=offline)
        self.s2 = SemanticScholar(client)
        self.crossref = Crossref(client)
        self.s2_rate_limited = False

    def lookup(self, kind: str, value: str, status: str) -> Paper:
        if self.s2_rate_limited:
            paper = self.s2.lookup_cached(kind, value, status=status)
            if paper is None:
                if kind != "doi":
                    raise ProviderError(
                        "이 실행에서 Semantic Scholar 호출 제한이 확인되었고 "
                        "로컬 캐시가 없습니다."
                    )
                paper, _ = self.crossref.lookup(value)
                paper.status = status
                return paper
            if not paper.doi:
                return paper
            try:
                crossref, _ = self.crossref.lookup(paper.doi)
            except ProviderError:
                return paper
            paper.title = crossref.title or paper.title
            paper.authors = crossref.authors or paper.authors
            paper.year = crossref.year or paper.year
            paper.metadata_sources = sorted(
                set(paper.metadata_sources + crossref.metadata_sources)
            )
            return paper
        try:
            paper = self.s2.lookup(kind, value, status=status)
        except ProviderError as error:
            if isinstance(error, RateLimitError):
                self.s2_rate_limited = True
            if kind != "doi":
                raise
            paper, _ = self.crossref.lookup(value)
            paper.status = status
            return paper
        if paper.doi:
            try:
                crossref, _ = self.crossref.lookup(paper.doi)
            except ProviderError:
                return paper
            paper.title = crossref.title or paper.title
            paper.authors = crossref.authors or paper.authors
            paper.year = crossref.year or paper.year
            paper.metadata_sources = sorted(
                set(paper.metadata_sources + crossref.metadata_sources)
            )
        return paper

    def references(self, paper: Paper) -> list[Paper]:
        references: list[Paper] = []
        if self.s2_rate_limited:
            references = self.s2.references_cached(paper) or []
        else:
            try:
                references = self.s2.references(paper)
            except ProviderError as error:
                if isinstance(error, RateLimitError):
                    self.s2_rate_limited = True
        if references or not paper.doi:
            return references
        try:
            _, raw_references = self.crossref.lookup(paper.doi)
        except ProviderError:
            return []
        result: list[Paper] = []
        for raw in raw_references:
            doi = raw.get("DOI") or raw.get("doi")
            if not doi:
                continue
            try:
                result.append(self.lookup("doi", normalize_doi(str(doi)), "reference"))
            except (ProviderError, ValueError):
                continue
        return result


def _s2_document(paper: Paper, status: str = "reference") -> dict[str, Any]:
    return make_document(
        ids={
            "doi": paper.doi,
            "arxiv": paper.arxiv,
            "openalex": None,
            "semantic_scholar": paper.semantic_scholar_id,
        },
        title=paper.title,
        year=paper.year,
        authors=paper.authors,
        status=status,
        sources=["semantic-scholar"],
        citation_count=paper.citation_count,
        citation_count_source="semantic-scholar",
        reference_count=paper.reference_count,
        primary_topic=paper.primary_topic,
        field_name=paper.field_name,
        publication_type=paper.publication_type,
        venue=paper.venue,
        is_open_access=paper.is_open_access,
        pdf_url=paper.pdf_url,
        is_retracted=paper.is_retracted,
    )


def _openalex_arxiv(ids: dict[str, Any]) -> str | None:
    value = ids.get("arxiv")
    if not value:
        return None
    try:
        return normalize_arxiv(str(value))
    except ValueError:
        return None


def _openalex_document(
    value: dict[str, Any],
    status: str = "reference",
) -> dict[str, Any]:
    authors = [
        _clean_text(str(authorship.get("author", {}).get("display_name")))
        for authorship in value.get("authorships") or []
        if authorship.get("author", {}).get("display_name")
    ]
    ids = value.get("ids") or {}
    doi = value.get("doi") or ids.get("doi")
    primary_topic = value.get("primary_topic") or {}
    topic_field = primary_topic.get("field") or {}
    primary_location = value.get("primary_location") or {}
    source = primary_location.get("source") or {}
    open_access = value.get("open_access") or {}
    best_oa_location = value.get("best_oa_location") or {}
    return make_document(
        ids={
            "doi": normalize_doi(str(doi)) if doi else None,
            "arxiv": _openalex_arxiv(ids),
            "openalex": value.get("id"),
            "semantic_scholar": None,
        },
        title=_clean_text(
            str(value.get("display_name") or value.get("title") or "")
        )
        or None,
        year=value.get("publication_year"),
        authors=authors,
        status=status,
        sources=["openalex"],
        citation_count=value.get("cited_by_count"),
        citation_count_source="openalex",
        reference_count=value.get("referenced_works_count"),
        primary_topic=(
            _clean_text(str(primary_topic.get("display_name")))
            if primary_topic.get("display_name")
            else None
        ),
        field_name=(
            _clean_text(str(topic_field.get("display_name")))
            if topic_field.get("display_name")
            else None
        ),
        publication_type=(
            str(value.get("type")) if value.get("type") else None
        ),
        venue=(
            _clean_text(str(source.get("display_name")))
            if source.get("display_name")
            else None
        ),
        is_open_access=open_access.get("is_oa"),
        pdf_url=(
            str(best_oa_location.get("pdf_url"))
            if best_oa_location.get("pdf_url")
            else (
                str(primary_location.get("pdf_url"))
                if primary_location.get("pdf_url")
                else None
            )
        ),
        is_retracted=value.get("is_retracted"),
    )


class OpenAlex:
    fields = (
        "id,doi,display_name,publication_year,authorships,ids,referenced_works,"
        "cited_by_count,referenced_works_count,primary_topic,type,"
        "primary_location,open_access,best_oa_location,is_retracted"
    )

    def __init__(self, client: JsonClient, api_key: str):
        if not api_key:
            raise ProviderError(
                "OPENALEX_API_KEY가 필요합니다. 키는 환경변수로 설정하세요."
            )
        self.client = client
        self.api_key = api_key

    def _query(self, **values: Any) -> str:
        return urlencode(values | {"api_key": self.api_key})

    def lookup_doi(self, doi: str, status: str = "reference") -> tuple[
        dict[str, Any], list[str]
    ]:
        identifier = quote(f"doi:{normalize_doi(doi)}", safe="")
        url = (
            f"{OPENALEX_BASE}/works/{identifier}?"
            f"{self._query(select=self.fields)}"
        )
        raw = self.client.get(url, {"User-Agent": "papergraph/0.2"})
        return _openalex_document(raw, status=status), list(
            raw.get("referenced_works") or []
        )

    def batch_works(
        self, openalex_ids: list[str], batch_size: int = 100
    ) -> tuple[list[dict[str, Any]], list[str]]:
        documents: list[dict[str, Any]] = []
        missing: list[str] = []
        for start in range(0, len(openalex_ids), batch_size):
            batch = [
                value.rstrip("/").rsplit("/", 1)[-1].upper()
                for value in openalex_ids[start : start + batch_size]
            ]
            query = self._query(
                filter=f"openalex_id:{'|'.join(batch)}",
                per_page=len(batch),
                select=self.fields,
            )
            payload = self.client.get(
                f"{OPENALEX_BASE}/works?{query}",
                {"User-Agent": "papergraph/0.2"},
            )
            values = payload.get("results") or []
            returned = {
                str(value.get("id", "")).rstrip("/").rsplit("/", 1)[-1].upper()
                for value in values
            }
            for value in values:
                documents.append(_openalex_document(value))
            missing.extend(identifier for identifier in batch if identifier not in returned)
        return documents, missing


def _merge_documents(
    left: dict[str, Any],
    right: dict[str, Any],
) -> dict[str, Any]:
    ids = {
        field: left["ids"].get(field) or right["ids"].get(field)
        for field in ("doi", "arxiv", "openalex", "semantic_scholar")
    }
    name = left.get("name") or right.get("name")
    title = left.get("title") or right.get("title")
    year = left.get("year") or right.get("year")
    authors = left.get("authors") or right.get("authors") or []
    left_citation_count = left.get("citation_count")
    citation_from_left = left_citation_count is not None
    citation_count = (
        left_citation_count if citation_from_left else right.get("citation_count")
    )

    def prefer_present(field: str) -> Any:
        value = left.get(field)
        return value if value is not None else right.get(field)

    return make_document(
        ids=ids,
        title=title,
        name=name,
        year=year,
        authors=authors,
        status=max(
            (str(left.get("status")), str(right.get("status"))),
            key=lambda value: STATUS_PRIORITY.get(value, -1),
        ),
        sources=sorted(set(left.get("sources", []) + right.get("sources", []))),
        unresolved_seed=left.get("id") or right.get("id"),
        citation_count=citation_count,
        citation_count_source=(
            left.get("citation_count_source")
            if citation_from_left
            else right.get("citation_count_source")
        ),
        reference_count=prefer_present("reference_count"),
        primary_topic=prefer_present("primary_topic"),
        field_name=prefer_present("field"),
        publication_type=prefer_present("publication_type"),
        venue=prefer_present("venue"),
        is_open_access=prefer_present("is_open_access"),
        pdf_url=prefer_present("pdf_url"),
        is_retracted=prefer_present("is_retracted"),
    )


def merge_document_list(values: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    for value in values:
        keys = document_identity_keys(value)
        match_index = next(
            (
                index
                for index, current in enumerate(merged)
                if keys & document_identity_keys(current)
            ),
            None,
        )
        if match_index is None:
            merged.append(value)
        else:
            merged[match_index] = _merge_documents(merged[match_index], value)
    return merged


class CitationProviders:
    """OpenAlex-first provider union used by the JSON/template pipeline."""

    def __init__(self, cache_dir: Path, offline: bool = False):
        client = JsonClient(cache_dir, offline=offline)
        self.openalex = OpenAlex(client, resolve_api_key("openalex") or "")
        self.s2 = SemanticScholar(client)
        self.crossref = Crossref(client)

    def _s2_lookup(self, kind: str, value: str, status: str) -> dict[str, Any]:
        return _s2_document(self.s2.lookup(kind, value, status=status), status)

    def _crossref_document(self, doi: str, status: str) -> tuple[
        dict[str, Any], list[dict[str, Any]]
    ]:
        paper, raw_references = self.crossref.lookup(doi)
        document = make_document(
            ids={
                "doi": paper.doi,
                "arxiv": paper.arxiv,
                "openalex": None,
                "semantic_scholar": paper.semantic_scholar_id,
            },
            title=paper.title,
            year=paper.year,
            authors=paper.authors,
            status=status,
            sources=["crossref"],
        )
        return document, raw_references

    def _crossref_references(
        self, values: list[dict[str, Any]]
    ) -> tuple[list[dict[str, Any]], list[str]]:
        documents: list[dict[str, Any]] = []
        unresolved: list[str] = []
        for value in values:
            doi = value.get("DOI") or value.get("doi")
            title = (
                value.get("article-title")
                or value.get("volume-title")
                or value.get("unstructured")
            )
            year_value = value.get("year")
            try:
                year = int(year_value) if year_value else None
            except (TypeError, ValueError):
                year = None
            seed = json.dumps(value, ensure_ascii=False, sort_keys=True)
            try:
                document = make_document(
                    ids={
                        "doi": normalize_doi(str(doi)) if doi else None,
                        "arxiv": None,
                        "openalex": None,
                        "semantic_scholar": None,
                    },
                    title=_clean_text(str(title)) if title else None,
                    year=year,
                    authors=[str(value["author"])] if value.get("author") else [],
                    status="reference",
                    sources=["crossref"],
                    unresolved_seed=seed,
                )
            except ValueError:
                continue
            if document["id"].startswith("unresolved:"):
                unresolved.append(document["id"])
            documents.append(document)
        return documents, unresolved

    def fetch(
        self,
        kind: str,
        value: str,
        name: str | None = None,
        status: str = "read",
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        attempted: list[str] = []
        succeeded: list[str] = []
        errors: dict[str, str] = {}
        candidates: list[dict[str, Any]] = []
        openalex_reference_ids: list[str] = []
        raw_crossref_references: list[dict[str, Any]] = []

        if kind == "arxiv":
            attempted.append("semantic-scholar")
            try:
                s2_root = self._s2_lookup("arxiv", value, status)
                candidates.append(s2_root)
                succeeded.append("semantic-scholar")
            except ProviderError as error:
                errors["semantic-scholar"] = str(error)
                raise ProviderError(
                    f"arXiv 루트 논문을 해석하지 못했습니다: {error}"
                ) from error
            doi = s2_root["ids"].get("doi")
        else:
            doi = normalize_doi(value)

        if doi:
            attempted.append("openalex")
            try:
                openalex_root, openalex_reference_ids = self.openalex.lookup_doi(
                    doi, status=status
                )
                candidates.insert(0, openalex_root)
                succeeded.append("openalex")
            except ProviderError as error:
                errors["openalex"] = str(error)
                if kind == "doi" and not candidates:
                    raise

            if "semantic-scholar" not in attempted:
                attempted.append("semantic-scholar")
                try:
                    candidates.append(self._s2_lookup("doi", doi, status))
                    succeeded.append("semantic-scholar")
                except ProviderError as error:
                    errors["semantic-scholar"] = str(error)

            attempted.append("crossref")
            try:
                crossref_root, raw_crossref_references = (
                    self._crossref_document(doi, status)
                )
                candidates.append(crossref_root)
                succeeded.append("crossref")
            except ProviderError as error:
                errors["crossref"] = str(error)

        if not candidates:
            raise ProviderError("어떤 공급자에서도 루트 논문을 조회하지 못했습니다.")

        root = merge_document_list(candidates)[0]
        root["status"] = status
        root["name"] = name.strip() if name and name.strip() else None
        root["display_name"] = root["name"] or root["title"] or root["id"]
        from .schema import note_path

        root["note_path"] = note_path(root["id"], root["display_name"])
        root["note_path_without_extension"] = str(
            Path(root["note_path"]).with_suffix("")
        )

        reference_candidates: list[dict[str, Any]] = []
        unresolved: list[str] = []
        if openalex_reference_ids:
            try:
                values, missing = self.openalex.batch_works(openalex_reference_ids)
                reference_candidates.extend(values)
                unresolved.extend(f"openalex:{value}" for value in missing)
                for identifier in missing:
                    reference_candidates.append(
                        make_document(
                            ids={
                                "doi": None,
                                "arxiv": None,
                                "openalex": identifier,
                                "semantic_scholar": None,
                            },
                            title=None,
                            year=None,
                            authors=[],
                            sources=["openalex"],
                        )
                    )
            except ProviderError as error:
                errors["openalex-references"] = str(error)

        if "semantic-scholar" in succeeded:
            try:
                s2_paper = Paper(
                    canonical_id=root["id"],
                    title=root["title"] or root["id"],
                    doi=root["ids"].get("doi"),
                    arxiv=root["ids"].get("arxiv"),
                    semantic_scholar_id=root["ids"].get("semantic_scholar"),
                )
                reference_candidates.extend(
                    _s2_document(paper)
                    for paper in self.s2.references(s2_paper)
                )
            except ProviderError as error:
                errors["semantic-scholar-references"] = str(error)

        crossref_values, crossref_unresolved = self._crossref_references(
            raw_crossref_references
        )
        reference_candidates.extend(crossref_values)
        unresolved.extend(crossref_unresolved)

        references = merge_document_list(reference_candidates)
        if not succeeded:
            collection_status = "unavailable"
        elif errors or unresolved:
            collection_status = "partial"
        else:
            collection_status = "complete"
        root["reference_collection"] = reference_collection(
            collection_status,
            attempted=attempted,
            succeeded=succeeded,
            unresolved_ids=sorted(set(unresolved)),
            errors=errors,
        )
        return root, references
