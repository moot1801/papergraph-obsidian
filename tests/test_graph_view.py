import json
import tempfile
import unittest
from pathlib import Path

from papergraph.graph_config import configure_graph
from papergraph.graph_metrics import (
    CitationGraphMetrics,
    calculate_citation_graph_metrics,
    dense_rank_ratios,
)
from papergraph.graph_profiles import BACKLINK_GRAPH_PROFILE
from papergraph.schema import make_document, reference_entry


class GraphMetricsTests(unittest.TestCase):
    @staticmethod
    def document(
        doi: str,
        *,
        status: str = "reference",
        references: list[dict] | None = None,
    ) -> dict:
        return make_document(
            ids={"doi": doi},
            title=doi,
            year=2025,
            authors=[],
            status=status,
            references=references,
        )

    def test_backlinks_count_unique_existing_sources(self):
        target = self.document("10.1000/target")
        root = self.document(
            "10.1000/root",
            status="read",
            references=[reference_entry(target), reference_entry(target)],
        )
        missing = self.document("10.1000/missing")
        root["references"].append(reference_entry(missing))

        metrics = calculate_citation_graph_metrics([root, target])

        self.assertEqual(metrics.backlink_counts[target["id"]], 1)
        self.assertEqual(metrics.local_reference_counts[root["id"]], 1)

    def test_dense_rank_uses_distinct_positive_values(self):
        ratios = dense_rank_ratios(
            {"zero": 0, **{f"one-{index}": 1 for index in range(20)}, "two": 2, "eight": 8}
        )

        self.assertIsNone(ratios["zero"])
        self.assertEqual(ratios["one-0"], 0.0)
        self.assertEqual(ratios["two"], 0.5)
        self.assertEqual(ratios["eight"], 1.0)

    def test_backlink_profile_spreads_small_integer_range(self):
        documents = [
            {"id": "read", "status": "read"},
            {"id": "interest", "status": "interest"},
            *[
                {"id": f"reference-{count}", "status": "reference"}
                for count in range(9)
            ],
        ]
        counts = {"read": 99, "interest": 99}
        counts.update({f"reference-{count}": count for count in range(9)})
        metrics = CitationGraphMetrics(
            backlink_counts=counts,
            local_reference_counts={paper_id: 0 for paper_id in counts},
        )

        properties = BACKLINK_GRAPH_PROFILE.node_properties(documents, metrics)

        self.assertEqual(properties["read"]["node_size"], 36)
        self.assertEqual(properties["read"]["graph_tier"], "read")
        self.assertEqual(properties["interest"]["node_size"], 36)
        self.assertEqual(properties["interest"]["graph_tier"], "interest")
        self.assertEqual(
            [properties[f"reference-{count}"]["node_size"] for count in range(9)],
            [6, 12, 21, 29, 38, 46, 55, 63, 72],
        )
        self.assertEqual(properties["reference-0"]["graph_tier"], "none")
        self.assertEqual(properties["reference-8"]["graph_tier"], "hub")


class GraphConfigTests(unittest.TestCase):
    def test_config_replaces_legacy_groups_and_preserves_user_settings(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / ".obsidian" / "graph.json"
            path.parent.mkdir()
            path.write_text(
                json.dumps(
                    {
                        "linkDistance": 321,
                        "colorGroups": [
                            {
                                "query": "tag:#custom",
                                "color": {"a": 1, "rgb": 1},
                            },
                            {
                                "query": "[status:reference]",
                                "color": {"a": 1, "rgb": 2},
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )

            configure_graph(root)

            settings = json.loads(path.read_text(encoding="utf-8"))
            queries = [group["query"] for group in settings["colorGroups"]]
            self.assertEqual(settings["linkDistance"], 321)
            self.assertIn("tag:#custom", queries)
            self.assertNotIn("[status:reference]", queries)
            self.assertIn("[status:read]", queries)
            self.assertIn("[status:interest]", queries)
            self.assertIn("[graph_tier:hub]", queries)


if __name__ == "__main__":
    unittest.main()
