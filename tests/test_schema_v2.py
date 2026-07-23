import unittest

from papergraph.schema import (
    make_document,
    reference_entry,
    validate_document,
)


class SchemaV2Tests(unittest.TestCase):
    def test_name_title_id_display_priority(self):
        named = make_document(
            ids={"doi": "10.1000/example"},
            title="Full Paper Title",
            name="Short",
            year=2024,
            authors=["Author"],
        )
        titled = make_document(
            ids={"arxiv": "2401.00001"},
            title="Full Paper Title",
            year=2024,
            authors=[],
        )
        identifier_only = make_document(
            ids={"openalex": "W123"},
            title=None,
            year=None,
            authors=[],
        )
        self.assertEqual(named["display_name"], "Short")
        self.assertEqual(titled["display_name"], "Full Paper Title")
        self.assertEqual(identifier_only["display_name"], "openalex:W123")

    def test_status_tag_is_managed_and_custom_tags_are_preserved(self):
        paper = make_document(
            ids={"doi": "10.1000/tags"},
            title="Tagged Paper",
            year=2024,
            authors=[],
            status="interest",
            tags=["read", "survey", "group1", "survey"],
        )

        self.assertEqual(paper["tags"], ["interest", "survey", "group1"])
        self.assertEqual(validate_document(paper), [])

    def test_id_path_and_reference_entry(self):
        paper = make_document(
            ids={"doi": "10.1000/example"},
            title="A Paper",
            name="Alias",
            year=2024,
            authors=[],
        )
        self.assertIn("doi-10-1000-example", paper["note_path"])
        entry = reference_entry(paper)
        self.assertEqual(entry["id"], "doi:10.1000/example")
        self.assertEqual(validate_document(paper), [])

    def test_optional_graph_metadata_is_normalized_and_validated(self):
        paper = make_document(
            ids={"doi": "10.1000/metrics"},
            title="Metrics Paper",
            year=2024,
            authors=[],
            citation_count=0,
            citation_count_source="openalex",
            reference_count=12,
            primary_topic="Computer Vision",
            field_name="Computer Science",
            publication_type="article",
            venue="Example Venue",
            is_open_access=False,
            pdf_url="https://example.test/paper.pdf",
            is_retracted=False,
        )
        self.assertEqual(paper["citation_count"], 0)
        self.assertEqual(paper["citation_count_source"], "openalex")
        self.assertIsNotNone(paper["citation_count_updated_at"])
        self.assertFalse(paper["is_open_access"])
        self.assertEqual(validate_document(paper), [])

        paper["citation_count"] = -1
        self.assertIn(
            "citation_count는 0 이상의 정수 또는 null이어야 합니다.",
            validate_document(paper),
        )


if __name__ == "__main__":
    unittest.main()
