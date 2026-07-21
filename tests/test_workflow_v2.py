import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from papergraph.schema import make_document
from papergraph.workflow import PaperGraph


class FakeCitationProviders:
    def __init__(self):
        self.calls = 0

    def fetch(self, kind, value, name=None):
        self.calls += 1
        root = make_document(
            ids={"doi": value if kind == "doi" else None, "arxiv": value if kind == "arxiv" else None},
            title="Root Paper",
            name=name,
            year=2025,
            authors=["Root Author"],
            status="read",
            sources=["fake"],
        )
        reference = make_document(
            ids={"openalex": "W123"},
            title="One Reference",
            year=2020,
            authors=["Reference Author"],
            status="reference",
            sources=["fake"],
        )
        second_reference = make_document(
            ids={"arxiv": "2401.00002"},
            title="Second Reference",
            year=2021,
            authors=[],
            status="reference",
            sources=["fake"],
        )
        return root, [reference, second_reference]


class WorkflowV2Tests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        (self.root / "templates").mkdir()
        source = Path(__file__).parents[1] / "templates" / "paper.md.j2"
        (self.root / "templates" / "paper.md.j2").write_text(
            source.read_text(encoding="utf-8"),
            encoding="utf-8",
        )

    def tearDown(self):
        self.temporary.cleanup()

    def test_fetch_creates_all_one_level_json_without_recursion(self):
        graph = PaperGraph(self.root, with_providers=False)
        fake = FakeCitationProviders()
        graph.providers = fake
        root, references = graph.fetch("10.1000/root", name="Alias")

        self.assertEqual(fake.calls, 1)
        self.assertEqual(len(references), 2)
        self.assertEqual(root["display_name"], "Alias")
        self.assertEqual(len(root["references"]), 2)
        self.assertEqual(references[0]["references"], [])
        self.assertEqual(references[1]["references"], [])
        self.assertEqual(len(graph.repository.documents()), 3)

    def test_add_rejection_does_not_write_or_render(self):
        graph = PaperGraph(self.root, with_providers=False)
        graph.providers = FakeCitationProviders()

        result = graph.add(
            "10.1000/root",
            name="Alias",
            confirm=lambda root: False,
        )

        self.assertIsNone(result)
        self.assertEqual(graph.repository.documents(), [])
        self.assertFalse((self.root / "papers").exists())

    def test_migration_backs_up_existing_generated_files(self):
        (self.root / "papers").mkdir()
        (self.root / "papers" / "old.md").write_text("old", encoding="utf-8")
        (self.root / "Papers.md").write_text(
            "Root Alias : DOI:10.1000/root\n",
            encoding="utf-8",
        )
        graph = PaperGraph(self.root, with_providers=False)
        graph.providers = FakeCitationProviders()

        backup, roots, references = graph.migrate_all(self.root / "Papers.md")

        self.assertEqual(roots, 1)
        self.assertEqual(references, 2)
        self.assertTrue((backup / "papers" / "old.md").exists())
        self.assertFalse((self.root / "papers" / "old.md").exists())
        root = next(
            value
            for value in graph.repository.documents()
            if value["status"] == "read"
        )
        self.assertEqual(root["name"], "Root Alias")

    def test_migration_render_failure_restores_backup(self):
        (self.root / "papers").mkdir()
        old = self.root / "papers" / "old.md"
        old.write_text("old content", encoding="utf-8")
        (self.root / "Papers.md").write_text(
            "Root Alias : DOI:10.1000/root\n",
            encoding="utf-8",
        )
        graph = PaperGraph(self.root, with_providers=False)
        graph.providers = FakeCitationProviders()

        with patch.object(
            graph.renderer, "render_all", side_effect=RuntimeError("render failed")
        ):
            with self.assertRaisesRegex(RuntimeError, "render failed"):
                graph.migrate_all(self.root / "Papers.md")

        self.assertEqual(old.read_text(encoding="utf-8"), "old content")


if __name__ == "__main__":
    unittest.main()
