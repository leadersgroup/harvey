"""Add ICP industries and places from ICP_ADD_INDUSTRIES and ICP_ADD_GEOGRAPHY
on every boot.

Each variable is a list separated by semicolons or new lines, for example
ICP_ADD_INDUSTRIES="Probate Attorney; Elder Law Attorney". Entries already in
the list (any letter case) are skipped, so running this on every boot changes
nothing after the first. Nothing is ever removed: to drop an entry, edit the
config file itself.

Edits the text in place (no YAML round-trip) so comments and layout survive.
Every config file present is updated, because the .local.yaml one replaces
the default when it exists, and the names changed with the sellbird rename.
"""
import os
import re
import sys
from pathlib import Path

FIELDS = {"industries": "ICP_ADD_INDUSTRIES", "geography": "ICP_ADD_GEOGRAPHY"}


def parse(raw: str | None) -> list[str]:
    items = [p.strip().strip("'\"").strip() for p in re.split(r"[;\n]", raw or "")]
    return list(dict.fromkeys(i for i in items if i))


def _quote(v: str) -> str:
    return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _unquote(v: str) -> str:
    v = v.split(" #", 1)[0].strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
        v = v[1:-1]
    return v.strip()


def apply(text: str, key: str, additions: list[str]) -> tuple[str, list[str]]:
    """Append the additions missing from icp.<key>. Returns (text, added)."""
    if not additions:
        return text, []
    icp = re.search(r"^icp[ \t]*:[ \t]*(#.*)?$", text, re.MULTILINE)
    if not icp:
        return text, []
    lines = text[icp.end():].split("\n")
    # lines[0] is the rest of the "icp:" line. The block ends at the next
    # line that is not indented (blank lines and comments don't end it).
    end = 1
    while end < len(lines) and (not lines[end].strip() or lines[end][0] in " \t#"):
        end += 1
    key_re = re.compile(rf"^(?P<indent>[ \t]+){key}[ \t]*:[ \t]*(?P<rest>.*)$")
    for i in range(1, end):
        m = key_re.match(lines[i])
        if not m:
            continue
        rest = m.group("rest").split(" #", 1)[0].strip()
        key_indent = len(m.group("indent"))
        if rest.startswith("[") and rest.endswith("]"):
            existing = [_unquote(x) for x in rest[1:-1].split(",") if x.strip()]
            item_lines: list[int] = []
            item_indent = " " * (key_indent + 2)
        elif rest:
            return text, []  # some other value: leave it alone
        else:
            existing, item_lines, item_indent = [], [], None
            j = i + 1
            while j < end:
                line = lines[j]
                if not line.strip() or line.lstrip().startswith("#"):
                    j += 1
                    continue
                lead = len(line) - len(line.lstrip())
                if lead < key_indent or (lead == key_indent and not line.lstrip().startswith("- ")):
                    break
                if line.lstrip().startswith("- "):
                    existing.append(_unquote(line.lstrip()[2:]))
                    item_lines.append(j)
                    item_indent = item_indent or line[:lead]
                j += 1
            item_indent = item_indent or " " * (key_indent + 2)
        have = {e.lower() for e in existing}
        added = [a for a in additions if a.lower() not in have]
        if not added:
            return text, []
        new = [f"{item_indent}- {_quote(a)}" for a in added]
        if rest.startswith("["):
            old = [f"{item_indent}- {_quote(e)}" for e in existing]
            lines[i] = f"{m.group('indent')}{key}:"
            lines[i + 1:i + 1] = old + new
        else:
            at = (item_lines[-1] if item_lines else i) + 1
            lines[at:at] = new
        return text[:icp.end()] + "\n".join(lines), added
    return text, []


def main() -> int:
    additions = {k: parse(os.environ.get(v)) for k, v in FIELDS.items()}
    if not any(additions.values()):
        return 0
    home = Path(os.environ.get("HARVEY_HOME") or os.getcwd())
    for name in ("harvey.yaml", "harvey.local.yaml", "sellbird.yaml", "sellbird.local.yaml"):
        path = home / name
        if not path.is_file():
            continue
        text = path.read_text()
        for key, items in additions.items():
            text, added = apply(text, key, items)
            if added:
                print(f"[railway] {name}: added {len(added)} to icp.{key}")
        if text != path.read_text():
            path.write_text(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
