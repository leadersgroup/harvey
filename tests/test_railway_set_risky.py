import importlib.util
from pathlib import Path

import yaml

spec = importlib.util.spec_from_file_location(
    "set_risky", Path(__file__).resolve().parents[1] / "railway" / "set_risky.py")
set_risky = importlib.util.module_from_spec(spec)
spec.loader.exec_module(set_risky)

CFG = "channels:\n  email:\n    provider: instantly\n    send_to_risky: true  # note\n    max_daily_sends: 50\n"


def test_turns_off_and_keeps_the_rest():
    out = set_risky.apply(CFG, False)
    assert yaml.safe_load(out)["channels"]["email"] == {
        "provider": "instantly", "send_to_risky": False, "max_daily_sends": 50}
    assert "# note" in out
    assert set_risky.apply(out, False) == out


def test_missing_key():
    bare = "channels:\n  email:\n    provider: instantly\n"
    assert set_risky.apply(bare, False) == bare
    assert yaml.safe_load(set_risky.apply(bare, True))["channels"]["email"]["send_to_risky"] is True


def test_parse():
    assert set_risky.parse("0") is False
    assert set_risky.parse("1") is True
    assert set_risky.parse(None) is None
    assert set_risky.parse("maybe") is None
