"""Tests for tools/welock_analysis_inbox.py. No network: `gh` is replaced by a fake runner."""

import copy
import json
import tempfile
import unittest
from pathlib import Path

from tools import welock_analysis_inbox as inbox

GOOD_DOC = {
    "schema": 1,
    "tool": "welock_owner_analysis",
    "tool_version": "1",
    "created": "2026-12-09T10:00:00",
    "model": "TOUCAEBL51",
    "cloud_battery_percent": 60,
    "status_frames": [
        {"length": 19, "hex": "55303c79b76c8f3d920f265554cf36a3f6690d"},
        {"length": 0, "hex": ""},
        {"length": 15, "hex": None},
    ],
}


def issue_with(doc_text: str, number: int = 7) -> dict:
    return {"number": number, "body": f"Hello\n\n```json\n{doc_text}\n```\n"}


def fake_run(items: list[dict]):
    calls: list[list[str]] = []

    def run(args: list[str]) -> str:
        calls.append(args)
        return json.dumps(items)

    run.calls = calls  # type: ignore[attr-defined]
    return run


class FetchTests(unittest.TestCase):
    def test_only_get_is_used_and_pull_requests_are_dropped(self) -> None:
        run = fake_run(
            [
                {"number": 1, "body": "x"},
                {"number": 2, "body": "y", "pull_request": {"url": "x"}},
            ]
        )
        issues = inbox.fetch_issues(run, "Ebenhoeh80/welock-bluetooth", "owner-analysis")
        self.assertEqual([issue["number"] for issue in issues], [1])
        for args in run.calls:  # type: ignore[attr-defined]
            self.assertIn("GET", args)
            self.assertNotIn("POST", args)
            self.assertNotIn("PATCH", args)
            self.assertNotIn("DELETE", args)

    def test_a_label_with_unsafe_characters_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            inbox.fetch_issues(fake_run([]), "Ebenhoeh80/welock-bluetooth", "a&state=open")


class ExtractTests(unittest.TestCase):
    def test_exactly_one_block_is_accepted(self) -> None:
        status, text = inbox.extract_json(issue_with("{}")["body"])
        self.assertEqual((status, text), ("OK", "{}"))

    def test_no_block_and_two_blocks_are_refused(self) -> None:
        self.assertEqual(inbox.extract_json("no json here")[0], "KEIN_JSON")
        two = "```json\n{}\n```\n```json\n{}\n```"
        self.assertEqual(inbox.extract_json(two)[0], "MEHRERE_JSON")

    def test_an_oversized_body_is_refused_before_parsing(self) -> None:
        big = "```json\n" + " " * (inbox.MAX_BODY_BYTES + 10) + "\n```"
        self.assertEqual(inbox.extract_json(big)[0], "ZU_GROSS")


class ValidationTests(unittest.TestCase):
    def test_the_good_document_is_valid(self) -> None:
        self.assertEqual(inbox.validate_document(copy.deepcopy(GOOD_DOC)), [])

    def test_an_unknown_key_is_reported_by_name_only(self) -> None:
        doc = copy.deepcopy(GOOD_DOC)
        doc["extra"] = "secret value"
        problems = inbox.validate_document(doc)
        self.assertEqual(problems, ["keys"])
        self.assertNotIn("secret value", " ".join(problems))

    def test_bad_battery_values_are_refused(self) -> None:
        for value in (True, 101, -1, "60"):
            with self.subTest(value=value):
                doc = copy.deepcopy(GOOD_DOC)
                doc["cloud_battery_percent"] = value
                self.assertIn("cloud_battery_percent", inbox.validate_document(doc))

    def test_a_model_with_slashes_or_spaces_is_refused(self) -> None:
        for model in ("../etc", "TOUCH 63", "a/b", "xy"):
            with self.subTest(model=model):
                doc = copy.deepcopy(GOOD_DOC)
                doc["model"] = model
                self.assertIn("model", inbox.validate_document(doc))

    def test_a_wrong_date_format_is_refused(self) -> None:
        doc = copy.deepcopy(GOOD_DOC)
        doc["created"] = "09.12.2026"
        self.assertIn("created", inbox.validate_document(doc))

    def test_a_frame_with_unknown_length_must_not_carry_hex(self) -> None:
        doc = copy.deepcopy(GOOD_DOC)
        doc["status_frames"] = [{"length": 15, "hex": "00" * 15}]
        self.assertIn("status_frames[0].hex", inbox.validate_document(doc))

    def test_a_hex_string_of_the_wrong_length_is_refused(self) -> None:
        doc = copy.deepcopy(GOOD_DOC)
        doc["status_frames"] = [{"length": 4, "hex": "55305a"}]
        self.assertIn("status_frames[0].hex", inbox.validate_document(doc))


class SecretRecheckTests(unittest.TestCase):
    def test_a_clean_document_has_no_findings(self) -> None:
        self.assertEqual(inbox.recheck_secrets(json.dumps(GOOD_DOC)), [])

    def test_mac_email_command_and_credential_words_are_found(self) -> None:
        self.assertIn("Bluetooth address", inbox.recheck_secrets("aa:bb:cc:dd:ee:ff"))
        self.assertIn("e-mail address", inbox.recheck_secrets("me@example.com"))
        self.assertIn("unlock command", inbox.recheck_secrets("U1ABCDEFGHIJKLM"))
        self.assertIn("credential word", inbox.recheck_secrets("password: x"))

    def test_the_secret_value_never_appears_in_a_status_line(self) -> None:
        issue = issue_with(json.dumps({**GOOD_DOC, "model": "me@example.com"}))
        line = inbox.check_issue(issue, None)
        self.assertIn("GEHEIMNIS_VERDACHT", line)
        self.assertNotIn("example.com", line)


class IssueCheckTests(unittest.TestCase):
    def test_a_good_issue_is_summarised_without_raw_content(self) -> None:
        line = inbox.check_issue(issue_with(json.dumps(GOOD_DOC)), None)
        self.assertTrue(line.startswith("#7 OK"))
        self.assertIn("model=TOUCAEBL51", line)
        self.assertIn("battery=60%", line)
        self.assertIn("1x0B", line)
        self.assertNotIn("55303c79", line)

    def test_the_placeholder_from_the_form_fails_the_schema(self) -> None:
        placeholder = '{"PASTE_THE_FULL_CONTENT_OF_YOUR_FILE_HERE": true}'
        line = inbox.check_issue(issue_with(placeholder), None)
        self.assertIn("SCHEMA_FEHLER", line)

    def test_saving_writes_only_checked_data_and_never_overwrites(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            save = Path(tmp)
            first = inbox.check_issue(issue_with(json.dumps(GOOD_DOC)), save)
            second = inbox.check_issue(issue_with(json.dumps(GOOD_DOC)), save)
            self.assertIn("saved=", first)
            self.assertIn("NICHT_GESPEICHERT", second)
            self.assertEqual(len(list(save.iterdir())), 1)


class CommunityKitInboxTests(unittest.TestCase):
    def test_schema_3_issue_is_reported_with_recomputed_verdict(self) -> None:
        from tests.test_re_contract import sample_document

        line = inbox.check_issue(issue_with(json.dumps(sample_document())), None)
        self.assertTrue(line.startswith("#7 READY_FOR_STATUS_SUPPORT"))
        self.assertIn("model=TOUCAEBL51", line)
        self.assertNotIn("5530013c", line)

    def test_schema_2_legacy_issue_is_still_accepted(self) -> None:
        from tests.test_re_contract import legacy_schema2_document

        line = inbox.check_issue(issue_with(json.dumps(legacy_schema2_document())), None)
        self.assertTrue(line.startswith("#7 READY_FOR_STATUS_SUPPORT"))
        self.assertNotIn("5530013c", line)

    def test_schema_3_with_forged_verdict_is_rejected(self) -> None:
        from tests.test_re_contract import sample_document

        doc = sample_document()
        doc["verdict"]["checks"]["unlock_verified"] = True
        line = inbox.check_issue(issue_with(json.dumps(doc)), None)
        self.assertIn("SCHEMA_FEHLER (verdict.checks)", line)

    def test_schema_3_with_secret_is_rejected_without_values(self) -> None:
        from tests.test_re_contract import sample_document

        doc = copy.deepcopy(sample_document())
        doc["model"] = "TOUCAEBL51"
        doc["observation"]["gatt"]["nus_write_uuid"] = "aa:bb:cc:dd:ee:ff"
        line = inbox.check_issue(issue_with(json.dumps(doc)), None)
        self.assertIn("GEHEIMNIS_VERDACHT", line)
        self.assertNotIn("aa:bb:cc:dd:ee:ff", line)


class MainTests(unittest.TestCase):
    def test_main_prints_one_line_per_issue_and_no_raw_content(self) -> None:
        import contextlib
        import io

        run = fake_run(
            [
                {"number": 3, "body": "no json"},
                {"number": 4, **issue_with(json.dumps(GOOD_DOC), 4)},
            ]
        )
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = inbox.main([], run=run)
        self.assertEqual(code, 0)
        text = out.getvalue()
        self.assertIn("#3 KEIN_JSON", text)
        self.assertIn("#4 OK", text)
        self.assertNotIn("55303c79", text)


if __name__ == "__main__":
    unittest.main()
