"""Static checks for the battery diagnostic's identity and translations."""

import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INTEGRATION = ROOT / "custom_components" / "welock_ble"


def test_battery_diagnostic_translations_are_present_in_every_language() -> None:
    files = [INTEGRATION / "strings.json", *sorted((INTEGRATION / "translations").glob("*.json"))]
    assert {file.stem for file in files} >= {"strings", "en", "de", "es", "fr"}
    for file in files:
        data = json.loads(file.read_text(encoding="utf-8"))
        assert data["entity"]["sensor"]["battery_last_read"]["name"].strip(), file
    strings = json.loads(files[0].read_text(encoding="utf-8"))
    english = json.loads((INTEGRATION / "translations" / "en.json").read_text(encoding="utf-8"))
    assert (
        strings["entity"]["sensor"]["battery_last_read"]
        == english["entity"]["sensor"]["battery_last_read"]
    )


def test_battery_diagnostic_has_stable_distinct_identity() -> None:
    tree = ast.parse((INTEGRATION / "sensor.py").read_text(encoding="utf-8"))
    classes = {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}
    for name, key in (
        ("WeLockBatterySensor", "battery"),
        ("WeLockBatteryLastReadSensor", "battery_last_read"),
    ):
        cls = classes[name]
        init = next(
            node
            for node in cls.body
            if isinstance(node, ast.FunctionDef) and node.name == "__init__"
        )
        assert any(isinstance(node, ast.Constant) and node.value == key for node in ast.walk(init))
