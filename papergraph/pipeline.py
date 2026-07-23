from __future__ import annotations

import re
from pathlib import Path
from typing import Any, NamedTuple

from .identifiers import (
    canonical_id,
    classify_input,
    identifier_keys,
    normalize_arxiv,
    normalize_doi,
)
from .model import Paper
from .pdf import identify_pdf, reference_queries
from .providers import ProviderError, Providers
from .repository import atomic_text
from .storage import Vault


def choose_search_result(query: str, candidates: list[Paper]) -> Paper:
    if not candidates:
        raise ProviderError(f"제목 검색 결과가 없습니다: {query}")
    print(f"\n제목 검색 결과: {query}")
    for number, paper in enumerate(candidates, 1):
        authors = ", ".join(paper.authors[:2])
        print(
            f"  {number:>2}. {paper.title} ({paper.year or '?'})"
            f" — {authors or '저자 미상'} [{paper.canonical_id}]"
        )
    while True:
        answer = input("논문 번호 선택(취소: q): ").strip().lower()
        if answer in {"q", "quit"}:
            raise KeyboardInterrupt
        if answer.isdigit() and 1 <= int(answer) <= len(candidates):
            return candidates[int(answer) - 1]
        print("표시된 번호를 입력하세요.")


def resolve_input(
    value: str,
    providers: Providers,
    status: str = "read",
) -> tuple[Paper, Path | None]:
    kind, normalized = classify_input(value)
    pdf_path: Path | None = None
    if kind == "pdf":
        pdf_path = Path(normalized)
        doi, arxiv = identify_pdf(pdf_path)
        if doi:
            kind, normalized = "doi", doi
        elif arxiv:
            kind, normalized = "arxiv", arxiv
        else:
            title = input("PDF 식별자를 찾지 못했습니다. 논문 제목 입력: ").strip()
            if not title:
                raise ValueError("논문 제목이 필요합니다.")
            paper = choose_search_result(title, providers.s2.search(title))
            paper.status = status
            return paper, pdf_path
    if kind in {"doi", "arxiv"}:
        return providers.lookup(kind, normalized, status), pdf_path
    paper = choose_search_result(normalized, providers.s2.search(normalized))
    paper.status = status
    return paper, pdf_path


def _parse_selection(value: str, size: int) -> set[int]:
    selected: set[int] = set()
    for part in value.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start_text, end_text = part.split("-", 1)
            start, end = int(start_text), int(end_text)
            if start > end:
                start, end = end, start
            selected.update(range(start, end + 1))
        else:
            selected.add(int(part))
    if any(number < 1 or number > size for number in selected):
        raise ValueError("선택 번호가 후보 범위를 벗어났습니다.")
    return selected


def review_references(
    vault: Vault,
    references: list[Paper],
    keywords: list[str],
    year_from: int | None,
    year_to: int | None,
) -> list[Paper]:
    unique: list[Paper] = []
    positions: dict[str, int] = {}
    for paper in references:
        keys = identifier_keys(paper.to_dict())
        key = next((item for item in keys if item in positions), None)
        if key is not None:
            current = unique[positions[key]]
            current.aliases = sorted(set(current.aliases + paper.aliases))
            continue
        position = len(unique)
        unique.append(paper)
        for item in keys:
            positions[item] = position

    defaults: set[int] = set()
    lowered_keywords = [value.casefold() for value in keywords]
    print(f"\nReference 후보 {len(unique)}개")
    for number, paper in enumerate(unique, 1):
        existing = vault.find_canonical(paper) is not None
        keyword_match = bool(lowered_keywords) and any(
            word in paper.title.casefold() for word in lowered_keywords
        )
        year_match = paper.year is not None
        if year_from is not None:
            year_match = year_match and paper.year >= year_from
        if year_to is not None:
            year_match = year_match and paper.year <= year_to
        range_configured = year_from is not None or year_to is not None
        selected = existing or keyword_match or (range_configured and year_match)
        if selected:
            defaults.add(number)
        marker = "x" if selected else " "
        known = "기존" if existing else "신규"
        print(
            f"  [{marker}] {number:>3}. {paper.title} "
            f"({paper.year or '?'}) [{known}; {paper.canonical_id}]"
        )
    if not unique:
        return []
    prompt = (
        "선택 번호/범위 입력(Enter=기본, all=전체, none=없음, 예: 1,3-5): "
    )
    while True:
        answer = input(prompt).strip().lower()
        try:
            if not answer:
                selected = defaults
            elif answer == "all":
                selected = set(range(1, len(unique) + 1))
            elif answer == "none":
                selected = set()
            else:
                selected = _parse_selection(answer, len(unique))
            return [paper for index, paper in enumerate(unique, 1) if index in selected]
        except (ValueError, TypeError) as error:
            print(f"선택 오류: {error}")


def sync_paper(
    vault: Vault,
    root: Paper,
    providers: Providers,
    keywords: list[str] | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    pdf_path: Path | None = None,
) -> Paper:
    references = providers.references(root)
    if not references and pdf_path:
        queries = reference_queries(pdf_path)
        if queries:
            print(
                f"API reference가 없어 PDF References 절의 "
                f"{len(queries)}개 항목을 fallback 검색합니다."
            )
        for query in queries:
            try:
                matches = providers.s2.search(query, limit=3)
            except ProviderError:
                continue
            if matches:
                print(f"\nPDF reference 후보: {query[:120]}")
                references.append(choose_search_result(query, matches))
    selected = review_references(
        vault,
        references,
        keywords or [],
        year_from,
        year_to,
    )
    target_ids: list[str] = []
    for reference in selected:
        reference.status = "reference"
        vault.stage(reference)
        target_ids.append(vault.find_canonical(reference) or reference.canonical_id)
    root.references = list(dict.fromkeys(target_ids))
    vault.stage(root)
    vault.commit()
    return root


class PaperEntry(NamedTuple):
    alias: str
    kind: str
    value: str
    status: str = "read"
    tags: tuple[str, ...] = ()


PAPER_LINE_RE = re.compile(
    r"^-\s+(?P<alias>.+?)\s+:\s+(?P<kind>DOI|ARXIV)\s*:\s*"
    r"(?P<value>[^\s|]+)"
    r"(?:\s*\|\s*TAGS\s*:\s*(?P<tags>.*?))?\s*$",
    re.IGNORECASE,
)
PAPERS_HEADER = (
    "# Papers\n\n"
    "<!-- 형식: - 별칭 : DOI:10.xxxx/xxxx [| TAGS:tag1, tag2] 또는 "
    "- 별칭 : ARXIV:2401.00001 [| TAGS:tag1, tag2] -->\n"
)
PAPER_SECTIONS = {"read": "Read", "interest": "Interest"}


def parse_papers_list(path: Path) -> list[PaperEntry]:
    entries: list[PaperEntry] = []
    seen: dict[tuple[str, str], int] = {}
    current_status = "read"
    for line_number, line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), 1
    ):
        text = line.strip()
        if not text or (text.startswith("<!--") and text.endswith("-->")):
            continue
        if text.startswith("#"):
            heading = text.lstrip("#").strip().casefold()
            if heading == "papers":
                continue
            if heading in PAPER_SECTIONS:
                current_status = heading
                continue
            raise ValueError(
                f"{path}:{line_number}: 지원하지 않는 섹션입니다: {text}"
            )
        if re.match(r"^-\s*\[[ xX]\]", text):
            raise ValueError(
                f"{path}:{line_number}: 체크박스 형식은 허용하지 않습니다. "
                "'- 별칭 : DOI:값' 또는 '- 별칭 : ARXIV:값'을 사용하세요."
            )
        match = PAPER_LINE_RE.match(text)
        if not match:
            raise ValueError(
                f"{path}:{line_number}: 잘못된 형식입니다. "
                "'- 별칭 : DOI:값' 또는 '- 별칭 : ARXIV:값'을 사용하세요."
            )
        alias = match.group("alias").strip()
        kind = match.group("kind").lower()
        raw_value = match.group("value").strip()
        if kind == "doi":
            value = normalize_doi(raw_value)
        else:
            value = normalize_arxiv(raw_value)
        if not alias:
            raise ValueError(f"{path}:{line_number}: 별칭 또는 제목이 비어 있습니다.")
        raw_tags = match.group("tags")
        tags: list[str] = []
        seen_tags: set[str] = set()
        if raw_tags is not None:
            if not raw_tags.strip():
                raise ValueError(f"{path}:{line_number}: TAGS 값이 비어 있습니다.")
            for raw_tag in raw_tags.split(","):
                tag = raw_tag.strip().removeprefix("#")
                if not tag or any(character.isspace() for character in tag):
                    raise ValueError(
                        f"{path}:{line_number}: 유효하지 않은 태그입니다: {raw_tag}"
                    )
                key_tag = tag.casefold()
                if key_tag in {"read", "interest", "reference"}:
                    continue
                if key_tag not in seen_tags:
                    tags.append(tag)
                    seen_tags.add(key_tag)
        key = (kind, value)
        if key in seen:
            raise ValueError(
                f"{path}:{line_number}: {kind.upper()}:{value}가 "
                f"{seen[key]}행과 중복됩니다."
            )
        seen[key] = line_number
        entries.append(
            PaperEntry(alias, kind, value, current_status, tuple(tags))
        )
    return entries


def _paper_entry(value: PaperEntry | tuple[str, str, str]) -> PaperEntry:
    if isinstance(value, PaperEntry):
        return value
    alias, kind, identifier = value
    return PaperEntry(alias, kind, identifier, "read")


def format_papers_list(
    entries: list[PaperEntry | tuple[str, str, str]],
) -> str:
    normalized = [_paper_entry(entry) for entry in entries]
    lines = [PAPERS_HEADER.rstrip(), ""]
    for status, heading in PAPER_SECTIONS.items():
        lines.extend([f"## {heading}", ""])
        for entry in normalized:
            if entry.status != status:
                continue
            line = (
                f"- {' '.join(entry.alias.split())} : "
                f"{entry.kind.upper()}:{entry.value}"
            )
            if entry.tags:
                line += f" | TAGS:{', '.join(entry.tags)}"
            lines.append(line)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def upsert_papers_list(path: Path, document: dict[str, Any]) -> bool:
    entries = parse_papers_list(path) if path.exists() else []
    ids = document.get("ids") or {}
    identities = {
        (kind, value)
        for kind in ("doi", "arxiv")
        if (value := ids.get(kind))
    }
    if not identities:
        raise ValueError("Papers.md에 기록할 DOI 또는 arXiv ID가 없습니다.")

    preferred_kind = "doi" if ids.get("doi") else "arxiv"
    preferred_value = str(ids[preferred_kind])
    alias = document.get("name") or document.get("title") or document["id"]
    status = str(document.get("status") or "")
    if status not in PAPER_SECTIONS:
        raise ValueError("Papers.md에는 read 또는 interest 논문만 기록할 수 있습니다.")
    document_tags = tuple(
        str(tag)
        for tag in document.get("tags", [])
        if str(tag).casefold() not in {"read", "interest", "reference"}
    )
    matched_tags = next(
        (
            entry.tags
            for entry in entries
            if (entry.kind, entry.value) in identities
        ),
        (),
    )
    replacement = PaperEntry(
        str(alias),
        preferred_kind,
        preferred_value,
        status,
        document_tags or matched_tags,
    )
    updated: list[PaperEntry] = []
    replaced = False
    for entry in entries:
        if (entry.kind, entry.value) in identities:
            if not replaced:
                updated.append(replacement)
                replaced = True
            continue
        updated.append(entry)
    if not replaced:
        updated.append(replacement)
    atomic_text(path, format_papers_list(updated))
    return not replaced


def fallback_paper(alias: str, kind: str, value: str, status: str = "read") -> Paper:
    if kind == "doi":
        return Paper(
            canonical_id=canonical_id(doi=value),
            title=alias,
            doi=value.lower(),
            aliases=[alias],
            status=status,
            metadata_sources=["Papers.md"],
        )
    return Paper(
        canonical_id=canonical_id(arxiv=value),
        title=alias,
        arxiv=value.lower(),
        aliases=[alias],
        status=status,
        metadata_sources=["Papers.md"],
    )


def import_list(vault: Vault, path: Path, providers: Providers) -> tuple[int, int]:
    entries = parse_papers_list(path)
    imported = 0
    failures = 0
    for entry in entries:
        alias, kind, value, status, _tags = entry
        try:
            paper = providers.lookup(kind, value, status=status)
        except (ProviderError, ValueError) as error:
            print(f"메타데이터 조회 실패, 식별자만 저장: {alias}: {error}")
            paper = fallback_paper(alias, kind, value, status=status)
            existing_id = vault.find_canonical(paper)
            existing = vault.get(existing_id) if existing_id else None
            if existing and any(
                source in {"crossref", "semantic-scholar"}
                for source in existing.metadata_sources
            ):
                paper = existing
            failures += 1
        paper.aliases = sorted(set(paper.aliases + [alias]))
        paper.metadata_sources = sorted(set(paper.metadata_sources + ["Papers.md"]))
        vault.stage(paper)
        imported += 1
    vault.commit()
    return imported, failures
