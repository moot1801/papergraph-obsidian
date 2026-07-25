import unittest

from benchmarks.workflow_benchmark import build_documents


class WorkflowBenchmarkFixtureTests(unittest.TestCase):
    def test_fixture_is_deterministic_and_has_requested_edges(self):
        first_documents, first_entries, first_edges = build_documents(
            100,
            500,
            20260725,
        )
        second_documents, second_entries, second_edges = build_documents(
            100,
            500,
            20260725,
        )

        self.assertEqual(first_documents, second_documents)
        self.assertEqual(first_entries, second_entries)
        self.assertEqual(first_edges, 500)
        self.assertEqual(second_edges, 500)
        self.assertEqual(len(first_documents), 100)
        self.assertEqual(
            sum(len(document["references"]) for document in first_documents),
            500,
        )
