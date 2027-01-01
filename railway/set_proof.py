"""Give the writer extra client stories to use as proof, on every boot.

PROOF_POINTS    stories or testimonials, one per line.

They are kept in a marked block at the end of the "Social Proof & Case
Studies" section of skills/product_knowledge.md, so they survive retraining.
Changing the variable replaces the block; clearing it removes the block. The
rest of the file is left alone, and running it again changes nothing.
"""
import os
import re
import sys
from pathlib import Path

START = "<!-- PROOF_POINTS start -->"
END = "<!-- PROOF_POINTS end -->"
BLOCK = re.compile(re.escape(START) + r".*?" + re.escape(END) + r"\n?", re.DOTALL)
HEADING = "## Social Proof & Case Studies"


def parse(raw: str | None) -> list[str]:
    items = [re.sub(r"^[-*]\s+", "", line.strip()) for line in (raw or "").splitlines()]
    return list(dict.fromkeys(i for i in items if i))


def apply(text: str, points: list[str]) -> str:
    text = BLOCK.sub("", text)
    if not points:
        return text
    block = "\n".join([START, *(f"- {p}" for p in points), END]) + "\n"
    m = re.search(r"^" + re.escape(HEADING) + r"[ \t]*\n.*?(?=^## |\Z)", text,
                  re.MULTILINE | re.DOTALL)
    if not m:
        return text.rstrip("\n") + f"\n\n{HEADING}\n{block}"
    body = m.group(0).rstrip("\n") + "\n"
    rest = text[m.end():]
    return text[:m.start()] + body + block + ("\n" + rest if rest.strip() else "")


def main() -> int:
    kb = Path(os.environ.get("HARVEY_HOME") or os.getcwd()) / "skills" / "product_knowledge.md"
    if not kb.is_file():
        return 0
    points = parse(os.environ.get("PROOF_POINTS"))
    before = kb.read_text(encoding="utf-8")
    after = apply(before, points)
    if after != before:
        kb.write_text(after, encoding="utf-8")
        print(f"[railway] product_knowledge.md: {len(points)} extra proof point(s)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
