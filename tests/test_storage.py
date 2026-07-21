import json
import tempfile
import unittest
from pathlib import Path

from papergraph.model import Paper
from papergraph.storage import Vault


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.vault = Vault(self.root)

    def tearDown(self):
        self.temporary.cleanup()

    def test_same_doi_reuses_one_node_and_preserves_aliases(self):
        first = Paper(
            canonical_id="doi:10.1000/example",
            title="Canonical Title",
            doi="10.1000/example",
            aliases=["First name"],
            status="read",
        )
        second = Paper(
            canonical_id="doi:10.1000/example",
            title="Canonical Title",
            doi="10.1000/example",
            aliases=["Second name"],
            status="read",
        )
        self.vault.stage(first)
        self.vault.stage(second)
        self.vault.commit()

        self.assertEqual(len(self.vault.registry["papers"]), 1)
        record = self.vault.registry["papers"][first.canonical_id]
        self.assertEqual(record["aliases"], ["First name", "Second name"])
        self.assertTrue((self.root / record["path"]).exists())

    def test_links_use_unique_path_but_show_title(self):
        cited = Paper(
            canonical_id="arxiv:2401.00001",
            title="Earlier Work",
            arxiv="2401.00001",
        )
        root = Paper(
            canonical_id="doi:10.1000/root",
            title="Root Work",
            doi="10.1000/root",
            status="read",
            references=[cited.canonical_id],
        )
        self.vault.stage(cited)
        self.vault.stage(root)
        self.vault.commit()

        root_record = self.vault.registry["papers"][root.canonical_id]
        text = (self.root / root_record["path"]).read_text(encoding="utf-8")
        cited_path = Path(
            self.vault.registry["papers"][cited.canonical_id]["path"]
        ).with_suffix("")
        self.assertIn(f"[[{cited_path.as_posix()}|Earlier Work]]", text)

    def test_arxiv_node_is_promoted_when_doi_is_discovered(self):
        arxiv = Paper(
            canonical_id="arxiv:2401.00001",
            title="Same Work",
            arxiv="2401.00001",
            semantic_scholar_id="abc",
        )
        doi = Paper(
            canonical_id="doi:10.1000/same",
            title="Same Work",
            doi="10.1000/same",
            arxiv="2401.00001",
            semantic_scholar_id="abc",
        )
        self.vault.stage(arxiv)
        self.vault.stage(doi)
        self.vault.commit()

        self.assertNotIn(arxiv.canonical_id, self.vault.registry["papers"])
        self.assertIn(doi.canonical_id, self.vault.registry["papers"])
        self.assertEqual(
            self.vault.registry["identifiers"]["arxiv:2401.00001"],
            doi.canonical_id,
        )

    def test_validation_finds_orphan_edge(self):
        root = Paper(
            canonical_id="doi:10.1000/root",
            title="Root",
            doi="10.1000/root",
            references=["doi:10.1000/missing"],
        )
        self.vault.stage(root)
        self.vault.commit()
        errors = self.vault.validate()
        self.assertTrue(any("고아 edge" in error for error in errors))

    def test_indexes_are_generated(self):
        paper = Paper(
            canonical_id="doi:10.1000/root",
            title="Root",
            doi="10.1000/root",
        )
        self.vault.stage(paper)
        self.vault.commit()
        papers = json.loads(self.vault.papers_index_path.read_text())
        edges = json.loads(self.vault.edges_index_path.read_text())
        self.assertEqual(len(papers), 1)
        self.assertEqual(edges, [])

    def test_title_change_moves_note_and_preserves_manual_section(self):
        paper = Paper(
            canonical_id="doi:10.1000/root",
            title="Old &amp; Title",
            doi="10.1000/root",
        )
        self.vault.stage(paper)
        self.vault.commit()
        old_record = self.vault.registry["papers"][paper.canonical_id]
        old_path = self.root / old_record["path"]
        old_path.write_text(
            old_path.read_text(encoding="utf-8") + "\n## My section\nkeep\n",
            encoding="utf-8",
        )

        paper.title = "New & Title"
        self.vault.stage(paper)
        self.vault.commit()
        new_record = self.vault.registry["papers"][paper.canonical_id]
        new_path = self.root / new_record["path"]

        self.assertNotEqual(old_path, new_path)
        self.assertFalse(old_path.exists())
        text = new_path.read_text(encoding="utf-8")
        self.assertIn("# New & Title", text)
        self.assertNotIn("# Old &amp; Title", text)
        self.assertIn("## My section\nkeep", text)


if __name__ == "__main__":
    unittest.main()
