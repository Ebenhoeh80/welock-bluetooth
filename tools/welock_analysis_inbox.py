"""Read owner analysis issues for the maintainer. Read-only: it only fetches and checks.

It lists issues with the label "owner-analysis" through `gh api` (GET only), takes the single JSON
block from each issue body, checks it against the file format written by welock_owner_analysis.py
or the community kit contracts (schema 2 and 3), and checks it again for secrets. It prints one status line per issue, with field names only, never
the content. It never comments, labels, closes or executes anything from an issue.

Usage: python tools/welock_analysis_inbox.py [--repo OWNER/REPO] [--label LABEL] [--save DIR]
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

try:
    import welock_re_contract as contract
    from welock_owner_analysis import SECRET_PATTERNS, SecretFound, find_secrets, write_document
except ImportError:
    from tools import welock_re_contract as contract
    from tools.welock_owner_analysis import (
        SECRET_PATTERNS,
        SecretFound,
        find_secrets,
        write_document,
    )

DEFAULT_REPO = "Ebenhoeh80/welock-bluetooth"
DEFAULT_LABEL = "owner-analysis"
MAX_BODY_BYTES = 64 * 1024
DOCUMENT_KEYS = {
    "schema",
    "tool",
    "tool_version",
    "created",
    "model",
    "cloud_battery_percent",
    "status_frames",
}
KNOWN_FRAME_LENGTHS = (0, 4, 19)
MAX_FRAMES = 20
JSON_BLOCK = re.compile(r"```json[ \t]*\r?\n(.*?)\r?\n```", re.DOTALL)
CREDENTIAL_WORDS = re.compile(r"(?i)passw|access_token|bearer|token\s*[:=]")
LABEL = re.compile(r"[A-Za-z0-9 _.-]{1,50}")
HEX = re.compile(r"[0-9a-f]*")

Runner = Callable[[list[str]], str]


def _gh_get(args: list[str]) -> str:
    """Run `gh` with a fixed argument list and no shell."""
    result = subprocess.run(["gh", *args], capture_output=True, text=True, check=True, shell=False)
    return result.stdout


def fetch_issues(run: Runner, repo: str, label: str) -> list[dict[str, Any]]:
    """Issues with the label, without pull requests. GET only."""
    if not LABEL.fullmatch(label):
        raise ValueError("Label contains characters that are not allowed.")
    raw = run(["api", "-X", "GET", f"repos/{repo}/issues?labels={label}&state=all&per_page=100"])
    items = json.loads(raw)
    if not isinstance(items, list):
        raise ValueError("Unexpected answer from GitHub.")
    return [item for item in items if isinstance(item, dict) and "pull_request" not in item]


def extract_json(body: str) -> tuple[str, str | None]:
    """Return (status, json_text). Exactly one ```json block is accepted."""
    if len(body.encode("utf-8")) > MAX_BODY_BYTES:
        return "ZU_GROSS", None
    blocks = JSON_BLOCK.findall(body)
    if not blocks:
        return "KEIN_JSON", None
    if len(blocks) > 1:
        return "MEHRERE_JSON", None
    return "OK", blocks[0]


def validate_document(doc: Any) -> list[str]:
    """Return the names of the fields that do not match the format. Never the values."""
    if not isinstance(doc, dict):
        return ["document"]
    problems: list[str] = []
    if set(doc) != DOCUMENT_KEYS:
        problems.append("keys")
    if doc.get("schema") != 1 or type(doc.get("schema")) is not int:
        problems.append("schema")
    if doc.get("tool") != "welock_owner_analysis":
        problems.append("tool")
    if not isinstance(doc.get("tool_version"), str):
        problems.append("tool_version")
    model = doc.get("model")
    if not (isinstance(model, str) and re.fullmatch(r"[A-Za-z0-9]{3,32}", model)):
        problems.append("model")
    battery = doc.get("cloud_battery_percent")
    if battery is not None and (type(battery) is not int or not 0 <= battery <= 100):
        problems.append("cloud_battery_percent")
    created = doc.get("created")
    try:
        datetime.strptime(str(created), "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        problems.append("created")
    frames = doc.get("status_frames")
    if not isinstance(frames, list) or not 1 <= len(frames) <= MAX_FRAMES:
        problems.append("status_frames")
        return problems
    for index, frame in enumerate(frames):
        problems.extend(_frame_problems(index, frame))
    return problems


def _frame_problems(index: int, frame: Any) -> list[str]:
    name = f"status_frames[{index}]"
    if not isinstance(frame, dict) or set(frame) != {"length", "hex"}:
        return [name]
    length, text = frame["length"], frame["hex"]
    if type(length) is not int or not 0 <= length <= 1024:
        return [name + ".length"]
    if length not in KNOWN_FRAME_LENGTHS:
        return [] if text is None else [name + ".hex"]
    if not isinstance(text, str) or len(text) != 2 * length or not HEX.fullmatch(text):
        return [name + ".hex"]
    return []


def recheck_secrets(text: str) -> list[str]:
    """Pattern check only; the maintainer does not know the owner's account values."""
    findings = find_secrets(text, [])
    findings += [label for label, pattern in SECRET_PATTERNS.items() if pattern.search(text)]
    if CREDENTIAL_WORDS.search(text):
        findings.append("credential word")
    return sorted(set(findings))


def summarise(doc: dict[str, Any]) -> str:
    frames = doc["status_frames"]
    lengths: dict[int, int] = {}
    for frame in frames:
        lengths[frame["length"]] = lengths.get(frame["length"], 0) + 1
    shape = ", ".join(f"{count}x{length}B" for length, count in sorted(lengths.items()))
    return (
        f"model={doc['model']} battery={doc['cloud_battery_percent']}% "
        f"frames=[{shape}] created={doc['created']}"
    )


def check_issue(issue: dict[str, Any], save_dir: Path | None) -> str:
    number = issue.get("number")
    body = issue.get("body") or ""
    status, text = extract_json(body)
    if status != "OK" or text is None:
        return f"#{number} {status}"
    findings = recheck_secrets(text)
    if findings:
        # The kinds of findings are not printed: the status alone is enough to decide what to do.
        return f"#{number} GEHEIMNIS_VERDACHT"
    try:
        doc = json.loads(text)
    except json.JSONDecodeError:
        return f"#{number} SCHEMA_FEHLER (json)"
    if doc.get("schema") in contract.SUPPORTED_SCHEMA_VERSIONS:
        problems = contract.validate_document(doc)
        if problems:
            return f"#{number} SCHEMA_FEHLER ({', '.join(problems)})"
        line = f"#{number} {doc['verdict']['status']} {contract.summarise(doc)}"
    else:
        problems = validate_document(doc)
        if problems:
            return f"#{number} SCHEMA_FEHLER ({', '.join(problems)})"
        line = f"#{number} OK {summarise(doc)}"
    if save_dir is not None:
        try:
            path = write_document(save_dir, doc, [])
            line += f" saved={path.name}"
        except (SecretFound, FileExistsError) as exc:
            line += f" NICHT_GESPEICHERT ({type(exc).__name__})"
    return line


def main(argv: Sequence[str] | None = None, run: Runner | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check owner analysis issues (read-only).")
    parser.add_argument("--repo", default=DEFAULT_REPO)
    parser.add_argument("--label", default=DEFAULT_LABEL)
    parser.add_argument(
        "--save", type=Path, default=None, help="Save checked files to this folder."
    )
    args = parser.parse_args(argv)
    try:
        issues = fetch_issues(run or _gh_get, args.repo, args.label)
    except (subprocess.CalledProcessError, ValueError, json.JSONDecodeError) as exc:
        print(f"Could not read the issues ({type(exc).__name__}).", file=sys.stderr)
        return 1
    if not issues:
        print("No owner analysis issues found.")
        return 0
    for issue in issues:
        print(check_issue(issue, args.save))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
