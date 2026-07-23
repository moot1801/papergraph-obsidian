import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from papergraph.model import Paper
from papergraph.pipeline import (
    PaperEntry,
    format_papers_list,
    parse_papers_list,
    review_references,
    sync_paper,
)
from papergraph.storage import Vault


class FakeProviders:
    def __init__(self, references):
        self._references = references
        self.reference_calls = 0

    def references(self, paper):
        self.reference_calls += 1
        return self._references


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.vault = Vault(self.root)

    def tearDown(self):
        self.temporary.cleanup()

    def test_sync_fetches_only_root_references(self):
        root = Paper(
            canonical_id="doi:10.1000/root",
            title="Root",
            doi="10.1000/root",
            status="read",
        )
        cited = Paper(
            canonical_id="doi:10.1000/cited",
            title="Cited",
            doi="10.1000/cited",
        )
        providers = FakeProviders([cited])
        with patch("builtins.input", return_value="all"):
            sync_paper(self.vault, root, providers)

        self.assertEqual(providers.reference_calls, 1)
        record = self.vault.registry["papers"][cited.canonical_id]
        self.assertEqual(record["status"], "reference")
        self.assertEqual(record["references"], [])

    def test_existing_reference_is_selected_by_default(self):
        existing = Paper(
            canonical_id="doi:10.1000/existing",
            title="Existing",
            doi="10.1000/existing",
        )
        new = Paper(
            canonical_id="doi:10.1000/new",
            title="New",
            doi="10.1000/new",
        )
        self.vault.stage(existing)
        with patch("builtins.input", return_value=""):
            selected = review_references(
                self.vault, [existing, new], [], None, None
            )
        self.assertEqual([paper.canonical_id for paper in selected], [existing.canonical_id])

    def test_parse_canonical_papers_format(self):
        source = self.root / "Papers.md"
        source.write_text(
            "# Papers\n\n"
            "<!-- 형식 안내 -->\n\n"
            "- First alias : DOI:10.1000/example\n"
            "- Second alias : ARXIV:2411.00771\n",
            encoding="utf-8",
        )
        self.assertEqual(
            parse_papers_list(source),
            [
                PaperEntry("First alias", "doi", "10.1000/example", "read"),
                PaperEntry("Second alias", "arxiv", "2411.00771", "read"),
            ],
        )

    def test_papers_sections_round_trip_status(self):
        source = self.root / "Papers.md"
        entries = [
            PaperEntry("Read", "doi", "10.1000/read", "read"),
            PaperEntry("Interest", "arxiv", "2401.00001", "interest"),
        ]
        source.write_text(format_papers_list(entries), encoding="utf-8")

        self.assertEqual(parse_papers_list(source), entries)
        text = source.read_text(encoding="utf-8")
        self.assertIn("## Read", text)
        self.assertIn("## Interest", text)

    def test_papers_sections_round_trip_custom_tags(self):
        source = self.root / "Papers.md"
        source.write_text(
            "# Papers\n\n## Read\n\n"
            "- Tagged : DOI:10.1000/tagged | "
            "TAGS:gaussian-splatting, survey, read\n\n"
            "## Interest\n",
            encoding="utf-8",
        )

        entries = parse_papers_list(source)

        self.assertEqual(
            entries,
            [
                PaperEntry(
                    "Tagged", "doi", "10.1000/tagged", "read",
                    ("gaussian-splatting", "survey"),
                )
            ],
        )
        self.assertIn("TAGS:gaussian-splatting, survey", format_papers_list(entries))

    def test_parse_rejects_duplicate_across_status_sections(self):
        source = self.root / "Papers.md"
        source.write_text(
            "# Papers\n\n## Read\n\n"
            "- Read : DOI:10.1000/example\n\n"
            "## Interest\n\n"
            "- Interest : DOI:10.1000/example\n",
            encoding="utf-8",
        )

        with self.assertRaisesRegex(ValueError, "중복"):
            parse_papers_list(source)

    def test_parse_rejects_checkbox_format(self):
        source = self.root / "Papers.md"
        source.write_text(
            "- [x] First alias : DOI:10.1000/example\n",
            encoding="utf-8",
        )

        with self.assertRaisesRegex(ValueError, "체크박스 형식은 허용하지 않습니다"):
            parse_papers_list(source)

    def test_parse_rejects_noncanonical_format(self):
        source = self.root / "Papers.md"
        source.write_text(
            "First alias : DOI:10.1000/example\n",
            encoding="utf-8",
        )

        with self.assertRaisesRegex(ValueError, "잘못된 형식입니다"):
            parse_papers_list(source)


if __name__ == "__main__":
    unittest.main()
