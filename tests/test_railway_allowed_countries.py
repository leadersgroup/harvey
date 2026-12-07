"""railway/set_heartbeat.py: ALLOWED_COUNTRIES sets compliance.allowed_countries on boot."""
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "set_heartbeat", Path(__file__).resolve().parent.parent / "railway" / "set_heartbeat.py")
h = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(h)


def test_inline_value_replaced():
    text = 'compliance:\n  opt_out_line: x\n  allowed_countries: ["US"]\n  do_not_contact: []\n'
    assert h.apply_countries(text, []) == (
        'compliance:\n  opt_out_line: x\n  allowed_countries: []\n  do_not_contact: []\n')


def test_block_list_replaced():
    text = "compliance:\n  allowed_countries:\n    - US\n    - CA\n  do_not_contact: []\n"
    assert h.apply_countries(text, ["GB"]) == (
        'compliance:\n  allowed_countries: ["GB"]\n  do_not_contact: []\n')


def test_added_when_missing():
    assert "allowed_countries: []" in h.apply_countries("compliance:\n  opt_out_line: x\n", [])
    assert h.apply_countries("usage:\n  a: 1\n", ["US"]).endswith(
        'compliance:\n  allowed_countries: ["US"]\n')


def test_env_parsing(monkeypatch):
    monkeypatch.setenv("ALLOWED_COUNTRIES", "any")
    assert h._countries_from_env() == []
    monkeypatch.setenv("ALLOWED_COUNTRIES", "us, uk,USA")
    assert h._countries_from_env() == ["US", "GB"]
    monkeypatch.setenv("ALLOWED_COUNTRIES", "United States")
    assert h._countries_from_env() is None
    monkeypatch.delenv("ALLOWED_COUNTRIES")
    assert h._countries_from_env() is None
