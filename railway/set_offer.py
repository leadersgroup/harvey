"""Point Harvey's emails at one ordering site, on every boot.

ORDER_SITE      the site prospects are sent to, for example "shop.example.com".
DROP_LINK_SITES sites Harvey must no longer mention or link, separated by
                semicolons or new lines, for example "old.example.com".

With DROP_LINK_SITES set, each config file present loses those sites from
channels.email.link_domains (so an email linking one is held), and the
"Ordering Channels" section of skills/product_knowledge.md is rewritten to
name ORDER_SITE only. Lines elsewhere in that file that name a dropped site
are removed. Running it again changes nothing. Unset, it does nothing.

Edits text in place (no YAML round-trip), like set_icp.py.
"""
import os
import re
import sys
from pathlib import Path

CONFIGS = ("harvey.yaml", "harvey.local.yaml", "sellbird.yaml", "sellbird.local.yaml")


def parse(raw: str | None) -> list[str]:
    items = [p.strip().strip("'\"").strip().lower() for p in re.split(r"[;\n]", raw or "")]
    return list(dict.fromkeys(i for i in items if i))


def drop_link_domains(text: str, drop: list[str]) -> tuple[str, list[str]]:
    """Remove the dropped sites from link_domains, block or inline list."""
    lines = text.split("\n")
    out, removed, in_block, block_indent = [], [], False, 0
    for line in lines:
        m = re.match(r"^(?P<i>[ \t]*)link_domains[ \t]*:[ \t]*(?P<rest>.*)$", line)
        if m:
            rest = m.group("rest").split(" #", 1)[0].strip()
            if rest.startswith("[") and rest.endswith("]"):
                items = [x.strip() for x in rest[1:-1].split(",") if x.strip()]
                kept = [x for x in items if x.strip("'\"").lower() not in drop]
                removed += [x.strip("'\"") for x in items if x not in kept]
                line = f"{m.group('i')}link_domains: [{', '.join(kept)}]"
                in_block = False
            else:
                in_block, block_indent = True, len(m.group("i"))
            out.append(line)
            continue
        if in_block:
            item = re.match(r"^(?P<i>[ \t]*)-[ \t]*(?P<v>.*)$", line)
            if item and len(item.group("i")) >= block_indent:
                v = item.group("v").split(" #", 1)[0].strip().strip("'\"").lower()
                if v in drop:
                    removed.append(v)
                    continue
            elif line.strip() and not line.strip().startswith("#"):
                in_block = False
        out.append(line)
    return "\n".join(out), removed


def rewrite_knowledge(text: str, site: str, drop: list[str]) -> str:
    section = (f"## Ordering Channels\nClients order at {site}. Point prospects to {site} only; "
               f"do not mention or link {', '.join(drop)}.\n")
    m = re.search(r"^## Ordering Channels[ \t]*\n.*?(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    if m:
        text = text[:m.start()] + section + ("\n" if text[m.end():].strip() else "") + text[m.end():]
    else:
        text = text.rstrip("\n") + "\n\n" + section
    keep = [l for l in text.split("\n")
            if l.startswith("## Ordering Channels") or l.startswith("Clients order at ")
            or not any(d in l.lower() for d in drop)]
    return "\n".join(keep)


def main() -> int:
    drop = parse(os.environ.get("DROP_LINK_SITES"))
    site = (os.environ.get("ORDER_SITE") or "").strip()
    if not drop:
        return 0
    home = Path(os.environ.get("HARVEY_HOME") or os.getcwd())
    for name in CONFIGS:
        path = home / name
        if not path.is_file():
            continue
        before = path.read_text(encoding="utf-8")
        after, removed = drop_link_domains(before, drop)
        if after != before:
            path.write_text(after, encoding="utf-8")
            print(f"[railway] {name}: link_domains no longer has {', '.join(removed)}", flush=True)
    kb = home / "skills" / "product_knowledge.md"
    if site and kb.is_file():
        before = kb.read_text(encoding="utf-8")
        after = rewrite_knowledge(before, site, drop)
        if after != before:
            kb.write_text(after, encoding="utf-8")
            print(f"[railway] product_knowledge.md: ordering site is {site} only", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
