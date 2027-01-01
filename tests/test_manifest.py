"""Unit tests for Home Assistant and HACS manifests."""

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Bump this together with the manifest, pyproject.toml and the changelog (RELEASING.md).
EXPECTED_VERSION = "3.3.0-rc.4"


class TestManifests(unittest.TestCase):
    """Test Home Assistant and HACS manifests."""

    def test_custom_components_manifest(self) -> None:
        """Validate manifest.json fields."""
        manifest_path = Path("custom_components/welock_ble/manifest.json")
        self.assertTrue(
            manifest_path.exists(), "custom_components/welock_ble/manifest.json must exist"
        )

        with manifest_path.open("r", encoding="utf-8") as f:
            data = json.load(f)

        self.assertEqual(data.get("domain"), "welock_ble")
        self.assertEqual(data.get("name"), "WeLock Smart Lock BLE")
        self.assertTrue(data.get("config_flow"))
        self.assertIn("@Ebenhoeh80", data.get("codeowners", []))
        self.assertEqual(data.get("iot_class"), "local_polling")
        self.assertRegex(data.get("version", ""), r"^\d+\.\d+\.\d+(-rc\.\d+)?$")
        self.assertIn("bleak-retry-connector>=3.1.0", data.get("requirements", []))
        self.assertIn("bluetooth_adapters", data.get("dependencies", []))
        self.assertTrue(any(m.get("local_name") == "WeLock*" for m in data.get("bluetooth", [])))

    def test_versions_agree(self) -> None:
        """Manifest, pyproject and the expected release version must be the same."""
        manifest = json.loads(
            (ROOT / "custom_components/welock_ble/manifest.json").read_text(encoding="utf-8")
        )
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        match = re.search(r'^version = "([^"]+)"$', pyproject, re.MULTILINE)
        self.assertIsNotNone(match, "pyproject.toml must declare a project version")
        assert match is not None  # for the type checker
        self.assertEqual(match.group(1), EXPECTED_VERSION)
        self.assertEqual(manifest.get("version"), EXPECTED_VERSION)

    def test_changelogs_have_sections_for_this_version(self) -> None:
        """A release without bilingual changelog sections would publish incomplete notes."""
        heading = re.compile(
            rf"^## \[{re.escape(EXPECTED_VERSION)}\] - \d{{4}}-\d{{2}}-\d{{2}}\s*$",
            re.MULTILINE,
        )
        for name in ("CHANGELOG.md", "CHANGELOG.de.md"):
            with self.subTest(changelog=name):
                changelog = (ROOT / name).read_text(encoding="utf-8")
                found = heading.search(changelog)
                self.assertIsNotNone(found, f"{name} needs a section for {EXPECTED_VERSION}")
                assert found is not None  # for the type checker
                rest = changelog[found.end() :]
                next_heading = re.search(r"^## ", rest, re.MULTILINE)
                section = rest[: next_heading.start()] if next_heading else rest
                self.assertTrue(
                    section.strip(), f"The {EXPECTED_VERSION} section in {name} must not be empty"
                )

    def test_bilingual_docs_link_each_other(self) -> None:
        """Language pairs must exist and point at each other."""
        pairs = (
            ("README.md", "README.de.md", "README.de.md", "README.md"),
            ("docs/PROTOCOL.md", "docs/PROTOCOL.de.md", "PROTOCOL.de.md", "PROTOCOL.md"),
            (
                "docs/ENGINEERING.md",
                "docs/ENGINEERING.de.md",
                "ENGINEERING.de.md",
                "ENGINEERING.md",
            ),
            (
                "docs/ARCHITECTURE.md",
                "docs/ARCHITECTURE.de.md",
                "ARCHITECTURE.de.md",
                "ARCHITECTURE.md",
            ),
            ("docs/API.md", "docs/API.de.md", "API.de.md", "API.md"),
            (
                "docs/OPERATIONS.md",
                "docs/OPERATIONS.de.md",
                "OPERATIONS.de.md",
                "OPERATIONS.md",
            ),
            ("docs/EVIDENCE.md", "docs/EVIDENCE.de.md", "EVIDENCE.de.md", "EVIDENCE.md"),
            (
                "docs/ISSUE_EXCHANGE_TEMPLATES.md",
                "docs/ISSUE_EXCHANGE_TEMPLATES.de.md",
                "ISSUE_EXCHANGE_TEMPLATES.de.md",
                "ISSUE_EXCHANGE_TEMPLATES.md",
            ),
            ("CHANGELOG.md", "CHANGELOG.de.md", "CHANGELOG.de.md", "CHANGELOG.md"),
            ("RELEASING.md", "RELEASING.de.md", "RELEASING.de.md", "RELEASING.md"),
        )
        for en_path, de_path, en_link, de_link in pairs:
            with self.subTest(pair=en_path):
                en_text = (ROOT / en_path).read_text(encoding="utf-8")
                de_text = (ROOT / de_path).read_text(encoding="utf-8")
                self.assertIn(en_link, en_text)
                self.assertIn(de_link, de_text)

    def test_evidence_ledger_snapshots_are_valid_json(self) -> None:
        """Both language versions carry one parseable snapshot for the current pre-release."""
        for name in ("docs/EVIDENCE.md", "docs/EVIDENCE.de.md"):
            with self.subTest(document=name):
                text = (ROOT / name).read_text(encoding="utf-8")
                blocks = re.findall(r"```json\n(.*?)\n```", text, re.DOTALL)
                self.assertEqual(len(blocks), 1)
                snapshot = json.loads(blocks[0])
                self.assertEqual(snapshot["release"]["tag"], f"v{EXPECTED_VERSION}")
                self.assertEqual(snapshot["open_pull_requests"], [])
                self.assertEqual(snapshot["open_issues"], [34, 58, 67])
                self.assertIn("TOUCAEBL51", snapshot["model_status"])
                self.assertEqual(snapshot["model_status"]["TOUCAEBL51"]["unlock"], "fail_closed")

    def test_all_translations_carry_the_sync_time_service_and_errors(self) -> None:
        """Every shipped language must describe the admin time-sync service and its refusals."""
        base = "custom_components/welock_ble/strings.json"
        names = [
            base,
            "custom_components/welock_ble/translations/en.json",
            "custom_components/welock_ble/translations/de.json",
            "custom_components/welock_ble/translations/es.json",
            "custom_components/welock_ble/translations/fr.json",
        ]
        error_keys = {
            "time_sync_wrong_device",
            "time_sync_not_supported",
            "time_sync_invalid_zone",
            "time_sync_no_fresh_manufacturer_data",
            "time_sync_offset_changed",
        }
        for name in names:
            data = json.loads((ROOT / name).read_text(encoding="utf-8"))
            with self.subTest(file=name):
                service = data["services"]["sync_time"]
                self.assertTrue(service["name"])
                self.assertTrue(service["description"])
                self.assertEqual(set(service["fields"]), {"device_id", "time_zone"})
                for field in service["fields"].values():
                    self.assertTrue(field["name"])
                    self.assertTrue(field["description"])
                self.assertLessEqual(error_keys, set(data["exceptions"]))
                for key in error_keys:
                    self.assertTrue(data["exceptions"][key]["message"], key)

    def test_hacs_manifest(self) -> None:
        """Validate hacs.json fields."""
        hacs_path = Path("hacs.json")
        self.assertTrue(hacs_path.exists(), "hacs.json must exist")

        with hacs_path.open("r", encoding="utf-8") as f:
            data = json.load(f)

        self.assertEqual(data.get("name"), "WeLock Smart Lock BLE")
        self.assertTrue(data.get("render_readme"))
        self.assertEqual(data.get("homeassistant"), "2025.7.0")


if __name__ == "__main__":
    unittest.main()
