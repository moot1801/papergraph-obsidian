import unittest

from papergraph.identifiers import (
    canonical_id,
    classify_input,
    normalize_arxiv,
    normalize_doi,
)


class IdentifierTests(unittest.TestCase):
    def test_doi_variants_are_canonicalized(self):
        expected = "10.1145/3592433"
        self.assertEqual(normalize_doi("DOI:10.1145/3592433"), expected)
        self.assertEqual(
            normalize_doi("https://doi.org/10.1145/3592433"), expected
        )
        self.assertEqual(normalize_doi("10.1145/3592433."), expected)
        self.assertEqual(canonical_id(doi=expected), f"doi:{expected}")

    def test_arxiv_version_is_removed(self):
        self.assertEqual(normalize_arxiv("arXiv:2411.00771v2"), "2411.00771")
        self.assertEqual(
            normalize_arxiv("https://arxiv.org/pdf/2411.00771v3.pdf"),
            "2411.00771",
        )

    def test_plain_title_is_not_misclassified(self):
        self.assertEqual(classify_input("Neural Radiance Fields")[0], "title")


if __name__ == "__main__":
    unittest.main()
