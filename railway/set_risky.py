"""Set channels.email.send_to_risky from SEND_TO_RISKY ("1" or "0"), on
every boot. Unset, the config is left as it is.

"risky" addresses are ones a verifier could not confirm (catch-all domains).
Edits the text in place (no YAML round-trip), like set_heartbeat.py. A file
without the key already has the default (off), so the key is only added when
turning it on.
"""
import os
import re
import sys
from pathlib import Path

CONFIGS = ("harvey.yaml", "harvey.local.yaml", "sellbird.yaml", "sellbird.local.yaml")
KEY_RE = re.compile(r"^([ \t]*send_to_risky[ \t]*:[ \t]*)[^\s#]+", re.MULTILINE)
EMAIL_RE = re.compile(r"^channels[ \t]*:[ \t]*\n(?:[ \t]+.*\n|[ \t]*\n)*?([ \t]+)email[ \t]*:[ \t]*$",
                      re.MULTILINE)


def parse(raw: str | None) -> bool | None:
    value = (raw or "").strip().lower()
    if value in ("1", "true", "yes", "on"):
        return True
    if value in ("0", "false", "no", "off"):
        return False
    if value:
        print(f"[railway] SEND_TO_RISKY={value!r} is not 1 or 0; ignored")
    return None


def apply(text: str, on: bool) -> str:
    value = "true" if on else "false"
    if KEY_RE.search(text):
        return KEY_RE.sub(rf"\g<1>{value}", text)
    m = EMAIL_RE.search(text) if on else None
    if m:
        return text[:m.end()] + f"\n{m.group(1)}  send_to_risky: true" + text[m.end():]
    return text


def main() -> int:
    on = parse(os.environ.get("SEND_TO_RISKY"))
    if on is None:
        return 0
    home = Path(os.environ.get("HARVEY_HOME") or os.getcwd())
    for name in CONFIGS:
        path = home / name
        if not path.is_file():
            continue
        before = path.read_text(encoding="utf-8")
        after = apply(before, on)
        if after != before:
            tmp = path.with_suffix(path.suffix + ".tmp")
            tmp.write_text(after, encoding="utf-8")
            tmp.replace(path)
            print(f"[railway] {name}: send_to_risky is now {'on' if on else 'off'}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
