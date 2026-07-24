import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from papergraph.cli import (
    build_parser,
    confirm_paper,
    confirm_removal,
    print_api_key_selections,
    print_removal_plan,
)
from papergraph.credentials import ApiKeySelection
from papergraph.removal import RemovalPlan
from papergraph.schema import make_document


class CliTests(unittest.TestCase):
    def setUp(self):
        self.paper = make_document(
            ids={"doi": "10.1000/example"},
            title="Full Paper Title",
            name="Alias",
            year=2024,
            authors=["First Author", "Second Author"],
            status="read",
            sources=["openalex", "semantic-scholar"],
        )

    def test_paper_confirmation_prints_resolved_metadata(self):
        output = io.StringIO()
        with patch("builtins.input", return_value="n"), redirect_stdout(output):
            accepted = confirm_paper(self.paper)

        self.assertFalse(accepted)
        text = output.getvalue()
        self.assertIn("제목: Full Paper Title", text)
        self.assertIn("ID: doi:10.1000/example", text)
        self.assertIn("연도: 2024", text)
        self.assertIn("저자: First Author, Second Author", text)

    def test_yes_paper_skips_interactive_prompt(self):
        output = io.StringIO()
        with patch("builtins.input", side_effect=AssertionError), redirect_stdout(output):
            accepted = confirm_paper(self.paper, yes_paper=True)

        self.assertTrue(accepted)
        self.assertIn("논문이 맞는 것으로 확인됨", output.getvalue())

    def test_add_parser_supports_yes_paper(self):
        args = build_parser().parse_args(
            [
                "add",
                "10.1000/example",
                "--yes-network",
                "--yes-paper",
                "--status",
                "interest",
            ]
        )
        self.assertTrue(args.yes_network)
        self.assertTrue(args.yes_paper)
        self.assertEqual(args.status, "interest")

    def test_render_parser_requires_all(self):
        args = build_parser().parse_args(["render", "--all"])
        self.assertTrue(args.all)

    def test_remove_parser_supports_dry_run_and_yes(self):
        args = build_parser().parse_args(
            ["remove", "10.1000/example", "--dry-run", "--yes"]
        )
        self.assertTrue(args.dry_run)
        self.assertTrue(args.yes)

    def test_removal_confirmation_accepts_yes(self):
        with patch("builtins.input", return_value="y"):
            self.assertTrue(confirm_removal())

    def test_removal_confirmation_rejects_identifier(self):
        with patch("builtins.input", return_value="doi:10.1000/example"):
            self.assertFalse(confirm_removal())

    def test_removal_plan_output_does_not_expose_network_operation(self):
        plan = RemovalPlan(
            target_id="doi:10.1000/example",
            target_title="Paper",
            target_name="Alias",
            incoming_roots=["Root"],
            removed_ids=[],
            demoted_ids=["doi:10.1000/example"],
            retained_reference_ids=["doi:10.1000/example"],
            removed_edge_count=2,
            remaining_entries=[],
            remaining_documents=[],
            original_ids={"doi:10.1000/example"},
        )
        output = io.StringIO()

        with redirect_stdout(output):
            print_removal_plan(plan)

        text = output.getvalue()
        self.assertIn("reference로 강등", text)
        self.assertIn("외부 API 호출: 없음", text)

    def test_keys_parser_supports_profile_selection(self):
        args = build_parser().parse_args(["keys", "use", "openalex", "lab"])
        self.assertEqual(args.keys_command, "use")
        self.assertEqual(args.provider, "openalex")
        self.assertEqual(args.profile, "lab")

    def test_keys_show_defaults_to_active_profile(self):
        args = build_parser().parse_args(["keys", "show", "openalex"])
        self.assertEqual(args.keys_command, "show")
        self.assertEqual(args.provider, "openalex")
        self.assertIsNone(args.profile)

    def test_api_key_selection_prints_profile_without_secret(self):
        selections = {
            "openalex": ApiKeySelection("openalex-secret", "profile", profile="lab"),
            "semantic-scholar": ApiKeySelection(
                "s2-secret",
                "environment",
                environment_variable="SEMANTIC_SCHOLAR_API_KEY",
            ),
        }
        output = io.StringIO()
        with patch(
            "papergraph.cli.resolve_api_key_selection",
            side_effect=lambda provider: selections[provider],
        ), redirect_stdout(output):
            print_api_key_selections()

        text = output.getvalue()
        self.assertIn("OpenAlex: profile/lab", text)
        self.assertIn(
            "Semantic Scholar: environment/SEMANTIC_SCHOLAR_API_KEY", text
        )
        self.assertNotIn("openalex-secret", text)
        self.assertNotIn("s2-secret", text)


if __name__ == "__main__":
    unittest.main()
