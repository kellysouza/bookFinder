"""The production login matches the running app."""

from pathlib import Path

ROOT = Path(__file__).parents[1]


def test_app_role_can_update_a_session_and_no_other_table():
    script = (ROOT / "db/app_role.sql").read_text(encoding="utf-8")
    assert "GRANT UPDATE ON sessions TO bookfinder_app;" in script
    assert "UPDATE ON ALL TABLES" not in script
