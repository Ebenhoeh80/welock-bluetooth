"""Build English-first release notes with a collapsible German translation."""

from __future__ import annotations

import re


def render_release_notes(english: str, german_changelog: str, version: str) -> str:
    """Append exactly the matching German section; never replace the English notes."""
    match = re.search(
        r"^## \[" + re.escape(version) + r"\][^\n]*\n(.*?)(?=^## \[|\Z)",
        german_changelog,
        re.S | re.M,
    )
    if not match or not match.group(1).strip():
        raise ValueError(f"CHANGELOG.de.md has no non-empty section for {version}")
    body = english.strip()
    marker = "<details>\n<summary>Deutsch</summary>"
    if marker in body:
        body = body.rsplit(marker, 1)[0].rstrip()
    legacy_marker = "## Deutsche Fassung / German"
    if legacy_marker in body:
        body = body.split(legacy_marker, 1)[0].rstrip()
    if not body:
        raise ValueError("English release notes are empty")
    return f"{body}\n\n{marker}\n\n{match.group(1).strip()}\n\n</details>\n"
