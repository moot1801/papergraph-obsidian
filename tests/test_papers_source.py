import tempfile
import unittest
from pathlib import Path

from papergraph.papers_source import (
    PaperEntry,
    format_papers_list,
    parse_papers_list,
)


class PapersSourceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)

    def tearDown(self):
        self.temporary.cleanup()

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
                    "Tagged",
                    "doi",
                    "10.1000/tagged",
                    "read",
                    ("gaussian-splatting", "survey"),
                )
            ],
        )
        self.assertIn(
            "TAGS:gaussian-splatting, survey",
            format_papers_list(entries),
        )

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

        with self.assertRaisesRegex(
            ValueError, "체크박스 형식은 허용하지 않습니다"
        ):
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
