"""Visible labels for generated reports whose analytics are not validated."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path


def label_unvalidated(paths: Iterable[Path], notice: str) -> None:
    """Insert a notice directly below the title of each Markdown report."""

    for path in paths:
        title, _, body = path.read_text(encoding="utf-8").partition("\n")
        path.write_text(f"{title}\n\n> NOT VALIDATED: {notice}\n{body}", encoding="utf-8")
