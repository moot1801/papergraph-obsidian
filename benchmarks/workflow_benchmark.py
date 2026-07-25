from __future__ import annotations

import argparse
from contextlib import contextmanager
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import platform
import random
import resource
import shutil
import tempfile
from time import perf_counter
import tracemalloc
from typing import Callable, Iterator
from unittest.mock import patch

from papergraph.papers_source import PaperEntry, format_papers_list
from papergraph.repository import PaperRepository, atomic_text
from papergraph.schema import make_document, reference_entry
from papergraph.workflow import PaperGraph


FIXED_FETCHED_AT = "2026-01-01T00:00:00+00:00"


@dataclass
class IoCounters:
    json_reads: int = 0
    json_read_bytes: int = 0
    atomic_replaces: int = 0
    atomic_replace_bytes: int = 0


@dataclass
class OperationResult:
    seconds: float
    python_peak_mib: float
    process_peak_rss_mib: float
    json_reads: int
    json_read_mib: float
    atomic_replaces: int
    atomic_replace_mib: float


def _fixed_document(**kwargs: object) -> dict:
    document = make_document(**kwargs)
    document["fetched_at"] = FIXED_FETCHED_AT
    return document


def build_documents(
    paper_count: int,
    requested_edge_count: int,
    seed: int,
) -> tuple[list[dict], list[PaperEntry], int]:
    if paper_count < 2:
        raise ValueError("paper_count must be at least 2")
    if requested_edge_count < 0:
        raise ValueError("requested_edge_count cannot be negative")

    root_count = max(1, paper_count // 10)
    reference_count = paper_count - root_count
    references = [
        _fixed_document(
            ids={"doi": f"10.9999/benchmark.reference.{index:07d}"},
            title=f"Benchmark Reference {index:07d}",
            year=2024,
            authors=["PaperGraph Benchmark"],
            status="reference",
            sources=["benchmark"],
        )
        for index in range(reference_count)
    ]

    maximum_edges = root_count * reference_count
    edge_count = min(requested_edge_count, maximum_edges)
    base_edges, remainder = divmod(edge_count, root_count)
    randomizer = random.Random(seed)
    offset = randomizer.randrange(reference_count)
    roots: list[dict] = []
    entries: list[PaperEntry] = []
    for root_index in range(root_count):
        root_edges = base_edges + (1 if root_index < remainder else 0)
        selected = [
            references[(offset + root_index * base_edges + edge_index) % reference_count]
            for edge_index in range(root_edges)
        ]
        root = _fixed_document(
            ids={"doi": f"10.9999/benchmark.root.{root_index:07d}"},
            title=f"Benchmark Root {root_index:07d}",
            year=2025,
            authors=["PaperGraph Benchmark"],
            name=f"Root {root_index:07d}",
            status="read",
            references=[reference_entry(value) for value in selected],
            sources=["benchmark"],
        )
        roots.append(root)
        entries.append(
            PaperEntry(
                alias=str(root["display_name"]),
                kind="doi",
                value=str(root["ids"]["doi"]),
                status="read",
            )
        )
    return [*references, *roots], entries, edge_count


def _directory_size(root: Path) -> int:
    return sum(path.stat().st_size for path in root.rglob("*") if path.is_file())


def _rss_mib() -> float:
    # Linux reports KiB. This benchmark currently targets the supported Linux setup.
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


@contextmanager
def measure_io(repository: PaperRepository) -> Iterator[IoCounters]:
    counters = IoCounters()
    original_load = repository.load_document_path
    original_replace = os.replace

    def counted_load(path: Path) -> dict:
        counters.json_reads += 1
        counters.json_read_bytes += path.stat().st_size
        return original_load(path)

    def counted_replace(source: str | bytes, destination: str | bytes) -> None:
        counters.atomic_replaces += 1
        counters.atomic_replace_bytes += Path(source).stat().st_size
        original_replace(source, destination)

    repository.load_document_path = counted_load  # type: ignore[method-assign]
    try:
        with patch("papergraph.repository.os.replace", counted_replace):
            yield counters
    finally:
        repository.load_document_path = original_load  # type: ignore[method-assign]


def measure_operation(
    repository: PaperRepository,
    operation: Callable[[], object],
) -> OperationResult:
    tracemalloc.start()
    started = perf_counter()
    with measure_io(repository) as counters:
        operation()
    elapsed = perf_counter() - started
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return OperationResult(
        seconds=elapsed,
        python_peak_mib=peak / (1024 * 1024),
        process_peak_rss_mib=_rss_mib(),
        json_reads=counters.json_reads,
        json_read_mib=counters.json_read_bytes / (1024 * 1024),
        atomic_replaces=counters.atomic_replaces,
        atomic_replace_mib=counters.atomic_replace_bytes / (1024 * 1024),
    )


def run_benchmark(
    paper_count: int,
    edge_count: int,
    seed: int,
) -> dict:
    with tempfile.TemporaryDirectory(prefix="papergraph-benchmark-") as temporary:
        root = Path(temporary)
        (root / "templates").mkdir()
        source_template = (
            Path(__file__).resolve().parents[1] / "templates" / "paper.md.j2"
        )
        shutil.copy2(source_template, root / "templates" / "paper.md.j2")

        graph = PaperGraph(root, with_providers=False)
        documents, entries, actual_edges = build_documents(
            paper_count,
            edge_count,
            seed,
        )
        graph.repository.save_all(documents)
        atomic_text(root / "Papers.md", format_papers_list(entries))

        operations: dict[str, OperationResult] = {}
        operations["initial_render"] = measure_operation(
            graph.repository,
            graph.render_all,
        )
        disk_after_initial = _directory_size(root)
        operations["unchanged_render"] = measure_operation(
            graph.repository,
            graph.render_all,
        )

        def validate_graph() -> None:
            errors = graph.validate(require_notes=True)
            if errors:
                raise RuntimeError(
                    "benchmark fixture validation failed: " + "; ".join(errors)
                )

        operations["validate"] = measure_operation(
            graph.repository,
            validate_graph,
        )
        plan_holder: list = []
        operations["plan_remove"] = measure_operation(
            graph.repository,
            lambda: plan_holder.append(
                graph.plan_remove(str(entries[0].value))
            ),
        )
        operations["apply_removal"] = measure_operation(
            graph.repository,
            lambda: graph.apply_removal(plan_holder[0]),
        )

        return {
            "environment": {
                "python": platform.python_version(),
                "platform": platform.platform(),
                "seed": seed,
            },
            "dataset": {
                "papers": paper_count,
                "requested_edges": edge_count,
                "actual_edges": actual_edges,
                "roots": len(entries),
            },
            "operations": {
                name: asdict(result) for name, result in operations.items()
            },
            "disk_mib": {
                "after_initial_render": disk_after_initial / (1024 * 1024),
                "after_removal": _directory_size(root) / (1024 * 1024),
            },
            "api": {
                "requests": 0,
                "cache_hits": 0,
                "cache_misses": 0,
            },
        }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Benchmark deterministic PaperGraph local workflows."
    )
    parser.add_argument("--papers", type=int, required=True)
    parser.add_argument("--edges", type=int, required=True)
    parser.add_argument("--seed", type=int, default=20260725)
    parser.add_argument("--output", type=Path)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    result = run_benchmark(args.papers, args.edges, args.seed)
    rendered = json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
