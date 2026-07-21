import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from papergraph.model import Paper
from papergraph.pipeline import parse_papers_list, review_references, sync_paper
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

    def test_parse_existing_papers_format(self):
        source = self.root / "Papers.md"
        source.write_text(
            "- [x] First alias : DOI:10.1000/example\n"
            "Second alias : ARXIV:2411.00771\n"
            "- [ ] Third alias 10.1000/third\n"
            "- [ ]\n",
            encoding="utf-8",
        )
        self.assertEqual(
            parse_papers_list(source),
            [
                ("First alias", "doi", "10.1000/example"),
                ("Second alias", "arxiv", "2411.00771"),
                ("Third alias", "doi", "10.1000/third"),
            ],
        )


if __name__ == "__main__":
    unittest.main()
