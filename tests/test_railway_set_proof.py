import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "set_proof", Path(__file__).resolve().parents[1] / "railway" / "set_proof.py")
set_proof = importlib.util.module_from_spec(spec)
spec.loader.exec_module(set_proof)

KB = "# Product\n\n## Social Proof & Case Studies\n- Old story\n\n## Pricing\n$10\n"


def test_adds_inside_the_section_and_is_stable():
    out = set_proof.apply(KB, ["New story"])
    assert out.index("Old story") < out.index("- New story") < out.index("## Pricing")
    assert set_proof.apply(out, ["New story"]) == out


def test_replaces_and_removes():
    out = set_proof.apply(KB, ["One"])
    two = set_proof.apply(out, ["Two"])
    assert "- Two" in two and "- One" not in two
    assert set_proof.apply(out, []) == KB


def test_adds_a_missing_section():
    out = set_proof.apply("# Product\n", ["One"])
    assert set_proof.HEADING in out and "- One" in out
    assert set_proof.apply(out, ["One"]) == out


def test_parse():
    assert set_proof.parse("- A\n\nB\nA") == ["A", "B"]
    assert set_proof.parse(None) == []
