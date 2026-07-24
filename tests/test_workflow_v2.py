import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from papergraph.schema import make_document, reference_entry
from papergraph.workflow import PaperGraph


class FakeCitationProviders:
    def __init__(self):
        self.calls = 0

    def fetch(self, kind, value, name=None, status="read"):
        self.calls += 1
        root = make_document(
            ids={"doi": value if kind == "doi" else None, "arxiv": value if kind == "arxiv" else None},
            title="Root Paper",
            name=name,
            year=2025,
            authors=["Root Author"],
            status=status,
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


class MigrationDemotionProviders:
    def fetch(self, kind, value, name=None, status="read"):
        referenced_root = make_document(
            ids={"doi": "10.1000/old-root"},
            title="Old Root",
            year=2024,
            authors=[],
            status="reference",
            sources=["fake"],
        )
        root = make_document(
            ids={"doi": value},
            title="Remaining Root",
            name=name,
            year=2025,
            authors=[],
            status=status,
            sources=["fake"],
        )
        return root, [referenced_root]


class DualIdentityProviders:
    def fetch(self, kind, value, name=None, status="read"):
        root = make_document(
            ids={
                "doi": "10.1000/dual-identity",
                "arxiv": "2401.00001",
            },
            title="Dual Identity Root",
            name=name,
            year=2025,
            authors=[],
            status=status,
            sources=["fake"],
        )
        return root, []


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
        self.assertFalse((self.root / "Papers.md").exists())

    def test_add_updates_papers_source_without_duplicates(self):
        graph = PaperGraph(self.root, with_providers=False)
        graph.providers = FakeCitationProviders()

        graph.add("10.1000/root", name="Alias", confirm=lambda root: True)
        graph.add("10.1000/root", name="Updated Alias", confirm=lambda root: True)

        source = (self.root / "Papers.md").read_text(encoding="utf-8")
        self.assertIn("# Papers", source)
        self.assertIn("- Updated Alias : DOI:10.1000/root", source)
        self.assertEqual(source.count("DOI:10.1000/root"), 1)
        self.assertNotIn("[x]", source)

    def test_add_restores_tags_through_alternate_identity(self):
        (self.root / "Papers.md").write_text(
            "# Papers\n\n## Read\n\n"
            "- Tagged : DOI:10.1000/dual-identity | TAGS:survey, group1\n\n"
            "## Interest\n",
            encoding="utf-8",
        )
        graph = PaperGraph(self.root, with_providers=False)
        graph.providers = DualIdentityProviders()

        result = graph.add(
            "arxiv:2401.00001",
            confirm=lambda root: True,
        )

        self.assertIsNotNone(result)
        root, _, _ = result
        self.assertEqual(root["tags"], ["read", "survey", "group1"])
        stored = graph.repository.get("doi:10.1000/dual-identity")
        self.assertIsNotNone(stored)
        self.assertEqual(stored["tags"], ["read", "survey", "group1"])

    def test_render_all_reconciles_stale_reference_note_path(self):
        graph = PaperGraph(self.root, with_providers=False)
        target = make_document(
            ids={"doi": "10.1000/target"},
            title="Current Target",
            year=2024,
            authors=[],
            status="reference",
            sources=["fake"],
        )
        stale_reference = reference_entry(target)
        stale_reference["note_path"] = "papers/obsolete/Old Target.md"
        stale_reference["note_path_without_extension"] = (
            "papers/obsolete/Old Target"
        )
        root = make_document(
            ids={"doi": "10.1000/root"},
            title="Root Paper",
            year=2025,
            authors=[],
            status="read",
            references=[stale_reference],
            sources=["fake"],
        )
        graph.repository.save_all([target, root])

        graph.render_all()

        stored = graph.repository.get(root["id"])
        self.assertIsNotNone(stored)
        self.assertEqual(
            stored["references"][0]["note_path"],
            target["note_path"],
        )
        self.assertEqual(graph.repository.validate(require_notes=True), [])

    def test_render_all_applies_papers_tags_without_network(self):
        graph = PaperGraph(self.root, with_providers=False)
        root = make_document(
            ids={
                "doi": "10.1000/render-tags",
                "arxiv": "2401.00001",
            },
            title="Tagged Root",
            year=2024,
            authors=[],
            status="read",
            tags=["old-tag"],
            sources=["fake"],
        )
        graph.repository.save(root)
        (self.root / "Papers.md").write_text(
            "# Papers\n\n## Read\n\n"
            "- Tagged : ARXIV:2401.00001 | TAGS:survey, group1\n\n"
            "## Interest\n",
            encoding="utf-8",
        )

        graph.render_all()

        stored = graph.repository.get(root["id"])
        self.assertIsNotNone(stored)
        self.assertEqual(stored["tags"], ["read", "survey", "group1"])
        note = (self.root / root["note_path"]).read_text(encoding="utf-8")
        self.assertIn('  - "read"', note)
        self.assertIn('  - "survey"', note)
        self.assertIn('  - "group1"', note)

    def test_add_interest_collects_references_and_updates_source(self):
        graph = PaperGraph(self.root, with_providers=False)
        graph.providers = FakeCitationProviders()

        result = graph.add(
            "10.1000/interest",
            name="Interesting",
            status="interest",
            confirm=lambda root: True,
        )

        self.assertIsNotNone(result)
        root, references, _ = result
        self.assertEqual(root["status"], "interest")
        self.assertEqual(len(root["references"]), 2)
        self.assertEqual(len(references), 2)
        self.assertTrue(all(value["status"] == "reference" for value in references))
        source = (self.root / "Papers.md").read_text(encoding="utf-8")
        self.assertIn("## Interest", source)
        self.assertIn("- Interesting : DOI:10.1000/interest", source)

    def test_add_without_status_preserves_existing_interest(self):
        graph = PaperGraph(self.root, with_providers=False)
        graph.providers = FakeCitationProviders()
        graph.add(
            "10.1000/root",
            status="interest",
            confirm=lambda root: True,
        )

        graph.add("10.1000/root", confirm=lambda root: True)

        root = graph.repository.get("doi:10.1000/root")
        self.assertIsNotNone(root)
        self.assertEqual(root["status"], "interest")

    def test_explicit_status_changes_existing_root(self):
        graph = PaperGraph(self.root, with_providers=False)
        graph.providers = FakeCitationProviders()
        graph.add(
            "10.1000/root",
            status="interest",
            confirm=lambda root: True,
        )

        graph.add(
            "10.1000/root",
            status="read",
            confirm=lambda root: True,
        )

        root = graph.repository.get("doi:10.1000/root")
        self.assertIsNotNone(root)
        self.assertEqual(root["status"], "read")

    def test_add_rejects_invalid_source_before_writing(self):
        (self.root / "Papers.md").write_text(
            "- [x] Alias : DOI:10.1000/root\n",
            encoding="utf-8",
        )
        graph = PaperGraph(self.root, with_providers=False)
        graph.providers = FakeCitationProviders()

        with self.assertRaisesRegex(ValueError, "체크박스 형식은 허용하지 않습니다"):
            graph.add("10.1000/root", name="Alias", confirm=lambda root: True)

        self.assertEqual(graph.repository.documents(), [])

    def test_validate_detects_source_and_root_drift(self):
        (self.root / "Papers.md").write_text(
            "- Missing : DOI:10.1000/missing\n",
            encoding="utf-8",
        )
        graph = PaperGraph(self.root, with_providers=False)
        graph.repository.save(
            make_document(
                ids={"doi": "10.1000/root"},
                title="Root Paper",
                year=2025,
                authors=[],
                status="read",
                sources=["fake"],
            )
        )

        errors = graph.validate(require_notes=False)

        self.assertTrue(any("기준 목록의 루트 JSON 없음" in error for error in errors))
        self.assertTrue(any("Papers.md 루트 누락" in error for error in errors))

    def test_migration_backs_up_existing_generated_files(self):
        (self.root / "papers").mkdir()
        (self.root / "papers" / "old.md").write_text("old", encoding="utf-8")
        (self.root / "Papers.md").write_text(
            "- Root Alias : DOI:10.1000/root\n",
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
            "- Root Alias : DOI:10.1000/root\n",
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

    def test_migration_demotes_removed_root_that_remains_a_reference(self):
        old_root = make_document(
            ids={"doi": "10.1000/old-root"},
            title="Old Root",
            name="Old Root",
            year=2024,
            authors=[],
            status="read",
            sources=["fake"],
        )
        graph = PaperGraph(self.root, with_providers=False)
        graph.repository.save(old_root)
        graph.providers = MigrationDemotionProviders()
        (self.root / "Papers.md").write_text(
            "- Remaining : DOI:10.1000/remaining\n",
            encoding="utf-8",
        )

        graph.migrate_all(self.root / "Papers.md")

        demoted = graph.repository.get("doi:10.1000/old-root")
        self.assertIsNotNone(demoted)
        self.assertEqual(demoted["status"], "reference")
        self.assertEqual(demoted["references"], [])

    def test_migration_restores_interest_status_from_source(self):
        graph = PaperGraph(self.root, with_providers=False)
        graph.providers = FakeCitationProviders()
        (self.root / "Papers.md").write_text(
            "# Papers\n\n## Read\n\n## Interest\n\n"
            "- Interesting : DOI:10.1000/interest | "
            "TAGS:slam, survey\n",
            encoding="utf-8",
        )

        graph.migrate_all(self.root / "Papers.md")

        root = graph.repository.get("doi:10.1000/interest")
        self.assertIsNotNone(root)
        self.assertEqual(root["status"], "interest")
        self.assertEqual(root["tags"], ["interest", "slam", "survey"])
        self.assertEqual(len(root["references"]), 2)
        note = (self.root / root["note_path"]).read_text(encoding="utf-8")
        self.assertIn('  - "interest"', note)
        self.assertIn('  - "slam"', note)
        self.assertIn('  - "survey"', note)
        self.assertEqual(graph.validate(require_notes=True), [])

    def test_migration_renders_tags_from_explicit_source(self):
        graph = PaperGraph(self.root, with_providers=False)
        graph.providers = FakeCitationProviders()
        (self.root / "Papers.md").write_text(
            "# Papers\n\n## Read\n\n"
            "- Stale : DOI:10.1000/interest | TAGS:stale\n\n"
            "## Interest\n",
            encoding="utf-8",
        )
        source = self.root / "Imported.md"
        source.write_text(
            "# Papers\n\n## Read\n\n## Interest\n\n"
            "- Interesting : DOI:10.1000/interest | TAGS:slam, selected\n",
            encoding="utf-8",
        )

        graph.migrate_all(source)

        root = graph.repository.get("doi:10.1000/interest")
        self.assertIsNotNone(root)
        self.assertEqual(root["status"], "interest")
        self.assertEqual(root["tags"], ["interest", "slam", "selected"])


if __name__ == "__main__":
    unittest.main()
