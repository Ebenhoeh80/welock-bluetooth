"""Summarize a sanitized WeLock diagnostic bundle for maintainers.

Reads JSON produced by tools/welock_diag_bundle.py and prints a compact,
human-readable summary. It never contacts the lock or cloud.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def _load(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SystemExit("Diagnostic file must contain a JSON object.")
    return data


def summarize(data: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append(f"tool={data.get('tool')} version={data.get('version')}")
    lines.append(f"created_utc={data.get('created_utc')}")
    platform = data.get("platform", {})
    if isinstance(platform, dict):
        lines.append(
            "platform="
            f"{platform.get('system')} {platform.get('release')} "
            f"python={platform.get('python')} bleak={platform.get('bleak')}"
        )
    inp = data.get("input", {})
    if isinstance(inp, dict):
        lines.append(
            "input="
            f"address={inp.get('address_redacted')} "
            f"timeout_s={inp.get('timeout_s')} "
            f"include_app_status={inp.get('include_app_status_request')}"
        )

    steps = data.get("steps", [])
    if isinstance(steps, list):
        lines.append("steps:")
        for s in steps:
            if not isinstance(s, dict):
                continue
            name = s.get("name")
            ok = s.get("ok")
            extra = {k: v for k, v in s.items() if k not in {"name", "ok"}}
            lines.append(f"  - {name}: {'ok' if ok else 'FAIL'} {extra}")

    frames = data.get("frames", [])
    if isinstance(frames, list):
        lines.append(f"frames={len(frames)}")
        for f in frames:
            if not isinstance(f, dict):
                continue
            lines.append(
                "  - "
                f"len={f.get('len')} battery_resp={f.get('is_battery_response')} "
                f"status_resp={f.get('is_status_response')} parsed={f.get('parsed')}"
            )
            if f.get("parse_error"):
                lines.append(f"    parse_error={f.get('parse_error')}")

    errors = data.get("errors", [])
    if isinstance(errors, list):
        lines.append(f"errors={len(errors)}")
        for e in errors:
            lines.append(f"  - {e}")

    advice = data.get("advice", [])
    if isinstance(advice, list) and advice:
        lines.append("advice:")
        for a in advice:
            lines.append(f"  - {a}")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Summarize a WeLock diagnostic JSON bundle.")
    parser.add_argument("path", type=Path, help="Path to welock-diag-*.json")
    args = parser.parse_args()
    print(summarize(_load(args.path)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
