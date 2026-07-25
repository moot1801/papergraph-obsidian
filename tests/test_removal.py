import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from papergraph import removal
from papergraph.cli import main
from papergraph.papers_source import (
    PaperEntry,
    format_papers_list,
    parse_papers_list,
)
from papergraph.repository import atomic_text
from papergraph.schema import make_document, reference_entry
from papergraph.workflow import PaperGraph


class RemovalTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        (self.root / "templates").mkdir()
        template = Path(__file__).parents[1] / "templates" / "paper.md.j2"
        (self.root / "templates" / "paper.md.j2").write_text(
            template.read_text(encoding="utf-8"), encoding="utf-8"
        )
        self.graph = PaperGraph(self.root, with_providers=False)

    def tearDown(self):
        self.temporary.cleanup()

    @staticmethod
    def document(
        doi: str,
        title: str,
        *,
        status: str = "reference",
        references: list[dict] | None = None,
    ) -> dict:
        return make_document(
            ids={"doi": doi},
            title=title,
            year=2024,
            authors=[],
            name=title if status in {"read", "interest"} else None,
            status=status,
            references=references,
            sources=["test"],
        )

    def seed(self, documents: list[dict], entries: list[tuple[str, str, str]]) -> None:
        self.graph.repository.save_all(documents)
        atomic_text(self.root / "Papers.md", format_papers_list(entries))
        self.graph.render_all()

    def test_remove_demotes_cited_root_and_prunes_its_orphan_reference(self):
        unique = self.document("10.1000/unique", "Unique")
        shared = self.document("10.1000/shared", "Shared")
        target = self.document(
            "10.1000/target",
            "Target",
            status="read",
            references=[reference_entry(unique), reference_entry(shared)],
        )
        remaining = self.document(
            "10.1000/remaining",
            "Remaining",
            status="read",
            references=[reference_entry(target), reference_entry(shared)],
        )
        remaining["references"][1]["note_path"] = "papers/stale.md"
        remaining["references"][1]["note_path_without_extension"] = "papers/stale"
        self.seed(
            [unique, shared, target, remaining],
            [
                ("Target", "doi", "10.1000/target"),
                ("Remaining", "doi", "10.1000/remaining"),
            ],
        )
        unique_note = self.root / unique["note_path"]

        plan = self.graph.plan_remove("10.1000/target")
        backup = self.graph.apply_removal(plan)

        documents = {value["id"]: value for value in self.graph.repository.documents()}
        self.assertTrue(plan.target_is_demoted)
        self.assertEqual(plan.incoming_roots, ["Remaining"])
        self.assertEqual(documents[target["id"]]["status"], "reference")
        self.assertEqual(documents[target["id"]]["references"], [])
        self.assertNotIn(unique["id"], documents)
        self.assertFalse(unique_note.exists())
        self.assertIn(shared["id"], documents)
        remaining_after = documents[remaining["id"]]
        self.assertEqual(
            remaining_after["references"][1]["note_path"], shared["note_path"]
        )
        self.assertTrue((backup / "Papers.md").exists())
        self.assertEqual(
            parse_papers_list(self.root / "Papers.md"),
            [PaperEntry("Remaining", "doi", "10.1000/remaining", "read")],
        )
        self.assertEqual(self.graph.validate(require_notes=True), [])

    def test_remove_uncited_root_and_all_orphans(self):
        cited = self.document("10.1000/cited", "Cited")
        target = self.document(
            "10.1000/target",
            "Target",
            status="read",
            references=[reference_entry(cited)],
        )
        self.seed(
            [target, cited],
            [("Target", "doi", "10.1000/target")],
        )

        plan = self.graph.plan_remove("10.1000/target")
        self.graph.apply_removal(plan)

        self.assertFalse(plan.target_is_demoted)
        self.assertEqual(self.graph.repository.documents(), [])
        self.assertEqual(parse_papers_list(self.root / "Papers.md"), [])
        self.assertEqual(self.graph.validate(require_notes=True), [])

    def test_reference_only_node_cannot_be_removed_directly(self):
        reference = self.document("10.1000/reference", "Reference")
        root = self.document(
            "10.1000/root",
            "Root",
            status="read",
            references=[reference_entry(reference)],
        )
        self.seed(
            [root, reference],
            [("Root", "doi", "10.1000/root")],
        )

        with self.assertRaisesRegex(ValueError, "루트 논문에만"):
            self.graph.plan_remove("10.1000/reference")

    def test_remove_interest_preserves_remaining_root_status(self):
        target = self.document(
            "10.1000/target",
            "Target",
            status="interest",
        )
        remaining = self.document(
            "10.1000/remaining",
            "Remaining",
            status="interest",
            references=[reference_entry(target)],
        )
        self.seed(
            [target, remaining],
            [
                PaperEntry("Target", "doi", "10.1000/target", "interest"),
                PaperEntry(
                    "Remaining", "doi", "10.1000/remaining", "interest"
                ),
            ],
        )

        plan = self.graph.plan_remove("10.1000/target")
        self.graph.apply_removal(plan)

        documents = {value["id"]: value for value in self.graph.repository.documents()}
        self.assertEqual(documents[target["id"]]["status"], "reference")
        self.assertEqual(documents[remaining["id"]]["status"], "interest")

    def test_plan_is_dry_and_apply_failure_restores_all_state(self):
        target = self.document("10.1000/target", "Target", status="read")
        self.seed(
            [target],
            [("Target", "doi", "10.1000/target")],
        )
        source_before = (self.root / "Papers.md").read_text(encoding="utf-8")
        note = self.root / target["note_path"]
        plan = self.graph.plan_remove("10.1000/target")

        self.assertEqual(
            (self.root / "Papers.md").read_text(encoding="utf-8"), source_before
        )
        self.assertTrue(note.exists())
        with patch.object(
            self.graph.renderer, "render_all", side_effect=RuntimeError("failed")
        ):
            with self.assertRaisesRegex(RuntimeError, "failed"):
                self.graph.apply_removal(plan)

        self.assertEqual(
            (self.root / "Papers.md").read_text(encoding="utf-8"), source_before
        )
        self.assertIsNotNone(self.graph.repository.get(target["id"]))
        self.assertTrue(note.exists())

    def test_cli_dry_run_changes_nothing(self):
        target = self.document("10.1000/target", "Target", status="read")
        self.seed(
            [target],
            [("Target", "doi", "10.1000/target")],
        )
        source_before = (self.root / "Papers.md").read_text(encoding="utf-8")
        documents_before = self.graph.repository.documents()
        output = StringIO()

        with redirect_stdout(output):
            result = main(
                [
                    "--vault",
                    str(self.root),
                    "remove",
                    "10.1000/target",
                    "--dry-run",
                ]
            )

        self.assertEqual(result, 0)
        self.assertIn("Dry run 완료", output.getvalue())
        self.assertEqual(
            (self.root / "Papers.md").read_text(encoding="utf-8"), source_before
        )
        self.assertEqual(self.graph.repository.documents(), documents_before)

    def test_apply_rejects_state_changed_after_plan(self):
        target = self.document("10.1000/target", "Target", status="read")
        self.seed(
            [target],
            [("Target", "doi", "10.1000/target")],
        )
        plan = self.graph.plan_remove("10.1000/target")
        atomic_text(
            self.root / "Papers.md",
            format_papers_list([("Changed", "doi", "10.1000/target")]),
        )

        with self.assertRaisesRegex(RuntimeError, "로컬 논문 데이터가 변경"):
            self.graph.apply_removal(plan)

        self.assertIsNotNone(self.graph.repository.get(target["id"]))

    def test_removal_plan_builds_identity_index_once(self):
        documents = [
            self.document(
                f"10.1000/root-{index:04d}",
                f"Root {index:04d}",
                status="read",
            )
            for index in range(200)
        ]
        entries = [
            PaperEntry(
                document["display_name"],
                "doi",
                document["ids"]["doi"],
                "read",
            )
            for document in documents
        ]

        with patch(
            "papergraph.removal.identity_keys",
            wraps=removal.identity_keys,
        ) as identity_keys:
            plan = removal.build_removal_plan(
                documents,
                entries,
                "doi:10.1000/root-0000",
            )

        self.assertEqual(plan.target_id, "doi:10.1000/root-0000")
        self.assertLessEqual(identity_keys.call_count, len(documents) + 1)

    def test_removal_plan_still_rejects_duplicate_identity(self):
        first = self.document("10.1000/duplicate", "First", status="read")
        second = self.document("10.1000/duplicate", "Second", status="read")

        with self.assertRaisesRegex(ValueError, "동일 식별자"):
            removal.build_removal_plan(
                [first, second],
                [
                    PaperEntry(
                        "First",
                        "doi",
                        "10.1000/duplicate",
                        "read",
                    )
                ],
                "doi:10.1000/duplicate",
            )


if __name__ == "__main__":
    unittest.main()
