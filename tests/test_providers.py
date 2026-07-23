import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from papergraph.providers import (
    JsonClient,
    ProviderError,
    Providers,
    RateLimitError,
    SemanticScholar,
    _clean_text,
    _merge_documents,
    _openalex_document,
    _paper_from_s2,
    _safe_url,
)


class ProviderTests(unittest.TestCase):
    def test_metadata_text_is_html_and_space_normalized(self):
        self.assertEqual(
            _clean_text("Splat &amp; Map\u00a0 <i>Paper</i>"),
            "Splat & Map Paper",
        )

    def test_rate_limit_fails_fast_for_fallback(self):
        with tempfile.TemporaryDirectory() as temporary:
            client = JsonClient(Path(temporary))
            error = HTTPError(
                "https://example.test",
                429,
                "Too Many Requests",
                hdrs=None,
                fp=None,
            )
            with patch("papergraph.providers.urlopen", side_effect=error), patch(
                "papergraph.providers.time.sleep"
            ) as sleep:
                with self.assertRaisesRegex(RateLimitError, "HTTP 429"):
                    client.get("https://example.test")
            self.assertEqual(
                [call.args[0] for call in sleep.call_args_list],
                [2, 4, 8],
            )

    def test_api_key_is_redacted_from_error_url(self):
        self.assertEqual(
            _safe_url("https://example.test/works?api_key=secret&select=id"),
            "https://example.test/works?api_key=%2A%2A%2A&select=id",
        )

    def test_semantic_scholar_requests_are_paced(self):
        class FakeClient:
            def __init__(self):
                self.arguments = None

            def get(self, url, headers=None, **kwargs):
                self.arguments = (url, headers, kwargs)
                return {
                    "paperId": "abc",
                    "title": "Example",
                    "externalIds": {"DOI": "10.1000/example"},
                }

        client = FakeClient()
        scholar = SemanticScholar(client)
        scholar.lookup("doi", "10.1000/example")

        self.assertEqual(client.arguments[2]["rate_limit_key"], "semantic-scholar")
        self.assertEqual(client.arguments[2]["min_interval"], 1.0)

    def test_s2_null_references_report_publisher_restriction(self):
        scholar = SemanticScholar(object())
        payload = {
            "data": None,
            "citingPaperInfo": {
                "title": "Restricted Paper",
                "openAccessPdf": {
                    "disclaimer": (
                        "The following paper fields have been elided by the "
                        "publisher: {'references'}."
                    )
                },
            },
        }

        with self.assertRaisesRegex(
            ProviderError, "출판사 정책에 따라 references 필드가 제외"
        ):
            scholar._references_from_payload(payload)

    def test_s2_empty_reference_array_is_valid(self):
        scholar = SemanticScholar(object())
        self.assertEqual(scholar._references_from_payload({"data": []}), [])

    def test_rate_limited_provider_still_uses_s2_cache(self):
        with tempfile.TemporaryDirectory() as temporary:
            providers = Providers(Path(temporary))
            url = providers.s2._lookup_url("arxiv", "2411.00771")
            cache_path = providers.s2.client._cache_path(url)
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(
                """
                {
                  "paperId": "abc",
                  "title": "Cached Paper",
                  "year": 2024,
                  "authors": [{"name": "Example Author"}],
                  "externalIds": {"ArXiv": "2411.00771"}
                }
                """,
                encoding="utf-8",
            )
            providers.s2_rate_limited = True
            paper = providers.lookup("arxiv", "2411.00771", "read")
            self.assertEqual(paper.title, "Cached Paper")

    def test_openalex_graph_metadata_is_extracted(self):
        document = _openalex_document(
            {
                "id": "https://openalex.org/W123",
                "doi": "https://doi.org/10.1000/example",
                "display_name": "Example Paper",
                "publication_year": 2024,
                "authorships": [],
                "ids": {},
                "cited_by_count": 0,
                "referenced_works_count": 7,
                "primary_topic": {
                    "display_name": "Computer Vision",
                    "field": {"display_name": "Computer Science"},
                },
                "type": "article",
                "primary_location": {
                    "source": {"display_name": "Example Venue"}
                },
                "open_access": {"is_oa": False},
                "best_oa_location": None,
                "is_retracted": False,
            }
        )
        self.assertEqual(document["citation_count"], 0)
        self.assertEqual(document["citation_count_source"], "openalex")
        self.assertEqual(document["reference_count"], 7)
        self.assertEqual(document["primary_topic"], "Computer Vision")
        self.assertFalse(document["is_open_access"])

    def test_s2_metadata_is_fallback_when_openalex_value_is_missing(self):
        left = _openalex_document(
            {
                "id": "https://openalex.org/W123",
                "doi": "https://doi.org/10.1000/example",
                "display_name": "Example Paper",
                "authorships": [],
                "ids": {},
            }
        )
        s2_paper = _paper_from_s2(
            {
                "paperId": "s2-id",
                "title": "Example Paper",
                "year": 2024,
                "authors": [],
                "externalIds": {"DOI": "10.1000/example"},
                "citationCount": 11,
                "referenceCount": 3,
                "publicationTypes": ["Conference"],
                "venue": "Example Conference",
                "isOpenAccess": True,
                "openAccessPdf": {"url": "https://example.test/paper.pdf"},
                "fieldsOfStudy": ["Computer Science"],
            }
        )
        from papergraph.providers import _s2_document

        merged = _merge_documents(left, _s2_document(s2_paper))
        self.assertEqual(merged["citation_count"], 11)
        self.assertEqual(merged["citation_count_source"], "semantic-scholar")
        self.assertEqual(merged["field"], "Computer Science")
        self.assertTrue(merged["is_open_access"])

    def test_merge_preserves_highest_root_status(self):
        reference = _openalex_document(
            {
                "id": "https://openalex.org/W123",
                "doi": "https://doi.org/10.1000/example",
                "display_name": "Example Paper",
                "authorships": [],
                "ids": {},
            },
            status="reference",
        )
        interest = dict(reference, status="interest")
        read = dict(reference, status="read")

        self.assertEqual(_merge_documents(reference, interest)["status"], "interest")
        self.assertEqual(_merge_documents(interest, read)["status"], "read")


if __name__ == "__main__":
    unittest.main()
