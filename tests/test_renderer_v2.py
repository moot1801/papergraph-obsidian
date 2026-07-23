import tempfile
import unittest
from pathlib import Path

from jinja2 import UndefinedError

from papergraph.graph_sync import GraphSynchronizer
from papergraph.renderer import PaperRenderer
from papergraph.repository import PaperRepository
from papergraph.schema import make_document, reference_entry


class RendererV2Tests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        (self.root / "templates").mkdir()
        source = Path(__file__).parents[1] / "templates" / "paper.md.j2"
        (self.root / "templates" / "paper.md.j2").write_text(
            source.read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        self.repository = PaperRepository(self.root)

    def tearDown(self):
        self.temporary.cleanup()

    def test_template_renders_id_based_reference_link(self):
        reference = make_document(
            ids={"arxiv": "2401.00001"},
            title="Reference Title",
            year=2024,
            authors=[],
        )
        root = make_document(
            ids={"doi": "10.1000/root"},
            title="Root Title",
            name="Root",
            year=2025,
            authors=["Example Author"],
            status="read",
            tags=["survey", "group1"],
            references=[reference_entry(reference)],
            citation_count=42,
            citation_count_source="openalex",
            reference_count=1,
            primary_topic="Computer Vision",
            field_name="Computer Science",
            publication_type="article",
            venue="Example Venue",
            is_open_access=True,
            pdf_url="https://example.test/root.pdf",
            is_retracted=False,
        )
        self.repository.save_all([reference, root])
        renderer = PaperRenderer(self.repository)
        paths = GraphSynchronizer(self.repository, renderer).sync()
        text = (self.root / root["note_path"]).read_text(encoding="utf-8")
        self.assertEqual(len(paths), 2)
        self.assertIn(
            f"[[{reference['note_path_without_extension']}|Reference Title]]",
            text,
        )
        self.assertIn("citation_count: 42", text)
        self.assertIn("backlink_count: 0", text)
        self.assertIn('backlink_tier: "read"', text)
        self.assertIn("node_size: 36", text)
        self.assertIn('  - "read"', text)
        self.assertIn('  - "survey"', text)
        self.assertIn('  - "group1"', text)
        reference_text = (self.root / reference["note_path"]).read_text(
            encoding="utf-8"
        )
        self.assertIn("backlink_count: 1", reference_text)
        self.assertIn('backlink_tier: "base"', reference_text)
        self.assertIn("node_size: 12", reference_text)
        self.assertIn('  - "reference"', reference_text)
        self.assertIn('primary_topic: "Computer Vision"', text)
        self.assertIn("is_open_access: true", text)

    def test_strict_undefined_rejects_missing_template_variable(self):
        (self.root / "templates" / "paper.md.j2").write_text(
            "{{ missing_value }}", encoding="utf-8"
        )
        paper = make_document(
            ids={"doi": "10.1000/root"},
            title="Root",
            year=2025,
            authors=[],
        )
        with self.assertRaises(UndefinedError):
            PaperRenderer(self.repository).render_document(paper)


if __name__ == "__main__":
    unittest.main()
