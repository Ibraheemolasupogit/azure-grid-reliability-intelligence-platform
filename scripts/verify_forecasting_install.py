"""Check that the optional forecasting dependencies are installed at their pinned versions."""

from __future__ import annotations

import platform
import sys
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ("numpy", "scikit-learn", "scipy", "joblib", "threadpoolctl")


def pins(text: str) -> dict[str, str]:
    entries = (line.split("==", 1) for line in text.splitlines() if "==" in line)
    return {name.strip(): version.strip() for name, version in entries if name.strip() in PACKAGES}


def main() -> int:
    expected = pins((ROOT / "constraints.txt").read_text(encoding="utf-8"))
    problems = [f"{name} has no pin in constraints.txt" for name in set(PACKAGES) - set(expected)]
    for name, version in sorted(expected.items()):
        try:
            installed = metadata.version(name)
        except metadata.PackageNotFoundError:
            installed = "not installed"
        print(f"{name}: {installed} (pinned {version})")
        if installed != version:
            problems.append(f"{name} is {installed}, expected {version}")
    if not problems:
        # Importing loads the compiled extensions, which metadata alone does not prove.
        import numpy  # noqa: F401
        from sklearn.ensemble import HistGradientBoostingRegressor  # noqa: F401
        from sklearn.linear_model import Ridge  # noqa: F401

        print(f"Imports succeeded on CPython {platform.python_version()} {platform.system()}.")
    for problem in problems:
        print(f"- {problem}")
    if problems:
        print(
            "The full quality gate and forecasting need the pinned extra:\n"
            '  python3 -m pip install -c constraints.txt -e ".[dev,forecasting]"\n'
            "With the development extra only, run make quality-core (not the quality gate)."
        )
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
