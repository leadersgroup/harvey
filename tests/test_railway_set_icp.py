import importlib.util
from pathlib import Path

import yaml

spec = importlib.util.spec_from_file_location(
    "set_icp", Path(__file__).resolve().parents[1] / "railway" / "set_icp.py")
set_icp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(set_icp)

FLUSH = """company:
  name: Example
icp:
  industries:
  - Accounting Firms
  - "Law Firms"
  geography:
  - "Springfield, IL"
  hiring_signals: []
channels:
  email:
    enabled: true
"""

INDENTED = """icp:
  industries:
    - "SaaS"   # main
  # a comment
  geography:
    - "United States"
  hiring_signals: []

channels: {}
"""


def test_parse_splits_and_dedups():
    assert set_icp.parse(' A; "B"\nA ;; ') == ["A", "B"]
    assert set_icp.parse(None) == []


def test_adds_missing_only_and_keeps_order():
    text, added = set_icp.apply(FLUSH, "industries", ["law firms", "Tax Firms"])
    assert added == ["Tax Firms"]
    data = yaml.safe_load(text)
    assert data["icp"]["industries"] == ["Accounting Firms", "Law Firms", "Tax Firms"]
    assert data["icp"]["geography"] == ["Springfield, IL"]
    assert data["channels"]["email"]["enabled"] is True


def test_second_run_changes_nothing():
    once, _ = set_icp.apply(FLUSH, "geography", ["United States"])
    twice, added = set_icp.apply(once, "geography", ["United States"])
    assert added == [] and twice == once
    assert yaml.safe_load(once)["icp"]["geography"] == ["Springfield, IL", "United States"]


def test_indented_lists_and_comments_survive():
    text, _ = set_icp.apply(INDENTED, "industries", ["Agencies"])
    text, _ = set_icp.apply(text, "geography", ["Ohio"])
    assert "# main" in text and "# a comment" in text
    data = yaml.safe_load(text)
    assert data["icp"]["industries"] == ["SaaS", "Agencies"]
    assert data["icp"]["geography"] == ["United States", "Ohio"]
    assert data["channels"] == {}


def test_inline_list_becomes_block():
    text, added = set_icp.apply(INDENTED, "hiring_signals", ["Paralegal"])
    assert added == ["Paralegal"]
    assert yaml.safe_load(text)["icp"]["hiring_signals"] == ["Paralegal"]


def test_no_icp_block_is_left_alone():
    assert set_icp.apply("usage: {}\n", "industries", ["X"]) == ("usage: {}\n", [])


def test_main_edits_every_config(tmp_path, monkeypatch):
    (tmp_path / "sellbird.yaml").write_text(INDENTED)
    (tmp_path / "sellbird.local.yaml").write_text(FLUSH)
    monkeypatch.setenv("HARVEY_HOME", str(tmp_path))
    monkeypatch.setenv("ICP_ADD_INDUSTRIES", "Probate Attorney")
    monkeypatch.setenv("ICP_ADD_GEOGRAPHY", "United States")
    set_icp.main()
    local = yaml.safe_load((tmp_path / "sellbird.local.yaml").read_text())
    assert local["icp"]["industries"][-1] == "Probate Attorney"
    assert local["icp"]["geography"] == ["Springfield, IL", "United States"]
    default = yaml.safe_load((tmp_path / "sellbird.yaml").read_text())
    assert default["icp"]["geography"] == ["United States"]
