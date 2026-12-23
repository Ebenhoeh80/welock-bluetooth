"""Release notes must keep English primary and the correct German section selectable."""

import unittest

from scripts.release_notes import render_release_notes


class ReleaseNotesTests(unittest.TestCase):
    def test_selects_exact_version_and_is_idempotent(self) -> None:
        changelog = "## [Unreleased]\n\n## [3.2.0-rc.2] - 2026-12-11\n\nDeutsch\n\n## [3.2.0-rc.1] - 2026-12-10\n\nAlt\n"
        english = "English release notes."
        rendered = render_release_notes(english, changelog, "3.2.0-rc.2")
        self.assertTrue(rendered.startswith(english))
        self.assertIn("<details>\n<summary>Deutsch</summary>\n\nDeutsch\n\n</details>", rendered)
        self.assertNotIn("Alt", rendered)
        self.assertEqual(render_release_notes(rendered, changelog, "3.2.0-rc.2"), rendered)

    def test_replaces_legacy_german_and_preserves_english_details(self) -> None:
        english = "English\n\n<details>\n<summary>Examples</summary>\nMore\n</details>"
        old = english + "\n\n## Deutsche Fassung / German\n\nAlt"
        rendered = render_release_notes(old, "## [1.0] - 2026-12-12\n\nNeu\n", "1.0")
        self.assertTrue(rendered.startswith(english))
        self.assertNotIn("Alt", rendered)
        self.assertIn("\n\nNeu\n\n</details>", rendered)

    def test_missing_empty_german_or_english_are_rejected(self) -> None:
        for english, changelog in (
            ("English", "## [1.0] - 2026-12-12\n\n## [0.9] - 2026-12-01\n\nOld\n"),
            ("English", "## [0.9] - 2026-12-01\n\nAlt\n"),
            ("", "## [1.0] - 2026-12-12\n\nDeutsch\n"),
        ):
            with self.subTest(english=english, changelog=changelog):
                with self.assertRaises(ValueError):
                    render_release_notes(english, changelog, "1.0")


if __name__ == "__main__":
    unittest.main()
