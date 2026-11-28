"""Record runtime-file checksums, then prove that a later step changed none of them."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from verification_workspace import ROOT, snapshot


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] not in {"save", "compare"}:
        print("usage: runtime_snapshot.py save|compare FILE")
        return 2
    action, path = argv[0], Path(argv[1])
    current = snapshot(ROOT)
    if action == "save":
        path.write_text(json.dumps(current), encoding="utf-8")
        print(f"Recorded {len(current)} runtime and dashboard files.")
        return 0
    before = json.loads(path.read_text(encoding="utf-8"))
    changed = sorted(
        name for name in before.keys() | current.keys() if before.get(name) != current.get(name)
    )
    for name in changed:
        print(f"- changed: {name}")
    print(f"Compared {len(before)} files: {len(changed)} changed.")
    return 1 if changed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
