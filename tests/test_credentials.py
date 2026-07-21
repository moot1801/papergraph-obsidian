import stat
import tempfile
import unittest
from pathlib import Path

from papergraph.credentials import (
    CredentialError,
    CredentialStore,
    masked_key_fragment,
    resolve_api_key,
    resolve_api_key_selection,
)


class CredentialStoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.path = Path(self.temporary.name) / "etc" / "papergraph" / "credentials.json"
        self.store = CredentialStore(self.path)

    def tearDown(self):
        self.temporary.cleanup()

    def test_add_use_remove_profiles_without_exposing_values(self):
        self.store.add("openalex", "personal", "first-secret")
        self.store.add("openalex", "lab", "second-secret")

        self.assertEqual(self.store.profiles("openalex"), ["lab", "personal"])
        self.assertEqual(self.store.active_profile("openalex"), "personal")
        self.assertEqual(self.store.active_key("openalex"), "first-secret")

        self.store.use("openalex", "lab")
        self.assertEqual(self.store.active_key("openalex"), "second-secret")

        self.store.remove("openalex", "lab")
        self.assertEqual(self.store.active_profile("openalex"), "personal")

    def test_credentials_file_is_owner_only(self):
        self.store.add("semantic-scholar", "default", "secret")
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.path.parent.stat().st_mode), 0o700)

    def test_active_profile_precedes_environment_fallback(self):
        self.store.add("openalex", "selected", "profile-key")
        self.assertEqual(
            resolve_api_key(
                "openalex",
                store=self.store,
                environ={"OPENALEX_API_KEY": "environment-key"},
            ),
            "profile-key",
        )
        selection = resolve_api_key_selection(
            "openalex",
            store=self.store,
            environ={"OPENALEX_API_KEY": "environment-key"},
        )
        self.assertEqual(selection.source, "profile")
        self.assertEqual(selection.profile, "selected")
        self.assertEqual(selection.description, "profile/selected")

    def test_environment_is_used_without_active_profile(self):
        self.assertEqual(
            resolve_api_key(
                "semantic-scholar",
                store=self.store,
                environ={"SEMANTIC_SCHOLAR_API_KEY": "environment-key"},
            ),
            "environment-key",
        )
        selection = resolve_api_key_selection(
            "semantic-scholar",
            store=self.store,
            environ={"SEMANTIC_SCHOLAR_API_KEY": "environment-key"},
        )
        self.assertEqual(selection.source, "environment")
        self.assertEqual(
            selection.description,
            "environment/SEMANTIC_SCHOLAR_API_KEY",
        )

    def test_duplicate_profile_requires_force(self):
        self.store.add("openalex", "personal", "first")
        with self.assertRaisesRegex(CredentialError, "--force"):
            self.store.add("openalex", "personal", "second")
        self.store.add("openalex", "personal", "second", force=True)
        self.assertEqual(self.store.active_key("openalex"), "second")

    def test_masked_key_shows_only_requested_characters(self):
        self.store.add("openalex", "personal", "abcd-very-secret-z")
        profile, masked = self.store.masked_key("openalex")
        self.assertEqual(profile, "personal")
        self.assertEqual(masked, "abcd…z")
        self.assertNotIn("very-secret", masked)

    def test_short_key_is_not_partially_disclosed(self):
        with self.assertRaisesRegex(CredentialError, "너무 짧아"):
            masked_key_fragment("abcde")


if __name__ == "__main__":
    unittest.main()
