"""Cached results must be reused, and refreshed when the inputs change."""

import pytest

from app.engine.analytics import project_inventory
from app.engine.dependency_analyzer import analyze_dependencies


def test_report_is_reused_until_a_file_changes(tmp_path):
    (tmp_path / "base.py").write_text("VALUE = 1\n")
    (tmp_path / "user.py").write_text("x = 1\n")

    first = analyze_dependencies(tmp_path)
    assert analyze_dependencies(tmp_path) is first
    assert first.relationships == []

    (tmp_path / "user.py").write_text("import base\n")
    edited = analyze_dependencies(tmp_path)
    assert edited.relationships == [("user", "base")]

    (tmp_path / "extra.py").write_text("import base\n")
    assert analyze_dependencies(tmp_path).total_modules == 3

    (tmp_path / "extra.py").unlink()
    assert analyze_dependencies(tmp_path).total_modules == 2


def test_inventory_sees_edits(tmp_path):
    (tmp_path / "test_a.py").write_text("def test_one():\n    pass\n")
    assert project_inventory(str(tmp_path))[0].test_count == 1

    (tmp_path / "test_a.py").write_text(
        "def test_one():\n    pass\n\ndef test_two():\n    pass\n"
    )
    assert project_inventory(str(tmp_path))[0].test_count == 2


def test_charts_are_cached_per_data_and_theme():
    pytest.importorskip("flet")  # chart colours come from the Flet theme module
    from app.charts import donut
    from app.theme import DARK_PALETTE, LIGHT_PALETTE

    data = [("High", 2, "#FF0000")]
    first = donut(data, DARK_PALETTE, "2", "findings", 180)
    assert donut(list(data), DARK_PALETTE, "2", "findings", 180) is first
    assert donut(data, LIGHT_PALETTE, "2", "findings", 180) != first
    changed = donut([("High", 2, "#00FF00")], DARK_PALETTE, "2", "findings", 180)
    assert changed != first
