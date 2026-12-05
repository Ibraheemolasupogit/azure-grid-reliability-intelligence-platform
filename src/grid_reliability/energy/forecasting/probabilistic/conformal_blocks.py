"""Non-overlapping origin blocks for block conformal score pools (E04A §7.2)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from itertools import pairwise

from grid_reliability.energy.forecasting.splits import ForecastOrigin

CONFORMAL_BLOCK_ORIGINS = 14


class ConformalBlockAssignmentError(ValueError):
    """Raised when origin block inputs are inconsistent."""


class ConformalBlockCatalogError(ValueError):
    """Raised when a block catalog is not prefix-safe for calibration."""


@dataclass(frozen=True)
class ConformalOriginBlock:
    """One non-overlapping block in chronological order."""

    block_index: int
    origins: tuple[ForecastOrigin, ...]
    listed_full: bool
    calendar_consecutive: bool
    calendar_gap_days: int

    @property
    def size(self) -> int:
        return len(self.origins)

    @property
    def complete(self) -> bool:
        """Pool-eligible block: 14 **consecutive calendar** daily origins."""

        return self.calendar_consecutive


@dataclass(frozen=True)
class ConformalBlockCatalog:
    """Deterministic block layout for a sorted origin universe."""

    blocks: tuple[ConformalOriginBlock, ...]
    origin_to_block: dict[date, int]

    def block_for(self, origin: ForecastOrigin) -> int | None:
        return self.origin_to_block.get(origin.day)

    def block(self, index: int) -> ConformalOriginBlock:
        return self.blocks[index]


def assign_non_overlapping_blocks(
    origins: Sequence[ForecastOrigin],
) -> ConformalBlockCatalog:
    """Pack origins into listed chunks of :data:`CONFORMAL_BLOCK_ORIGINS` in sorted day order.

    * Duplicate origin days in ``origins`` raise :class:`ConformalBlockAssignmentError`.
    * **Listed full:** exactly 14 origins in the chunk (calendar gaps allowed).
    * **Calendar consecutive:** listed full **and** each consecutive pair is exactly one
      calendar day apart (no missing origins inside the chunk). Only calendar-consecutive
      blocks are **pool-complete**; a listed-full chunk with gaps is **not** complete.
    * The trailing chunk may have ``listed_full=False``.
    """

    if not origins:
        return ConformalBlockCatalog((), {})

    unique_days: list[date] = []
    seen: set[date] = set()
    for origin in origins:
        if origin.day in seen:
            raise ConformalBlockAssignmentError(
                f"Duplicate origin day in block assignment: {origin.day}."
            )
        seen.add(origin.day)
        unique_days.append(origin.day)

    sorted_days = sorted(unique_days)
    blocks: list[ConformalOriginBlock] = []
    origin_to_block: dict[date, int] = {}
    index = 0
    offset = 0
    while offset < len(sorted_days):
        chunk_days = sorted_days[offset : offset + CONFORMAL_BLOCK_ORIGINS]
        chunk_origins = tuple(ForecastOrigin(day) for day in chunk_days)
        gap_in_chunk = 0
        listed_full = len(chunk_days) == CONFORMAL_BLOCK_ORIGINS
        calendar_consecutive = listed_full
        for left, right in pairwise(chunk_days):
            gap = (right - left).days - 1
            gap_in_chunk += max(0, gap)
            if (right - left).days != 1:
                calendar_consecutive = False
        block = ConformalOriginBlock(
            index,
            chunk_origins,
            listed_full,
            calendar_consecutive,
            gap_in_chunk,
        )
        blocks.append(block)
        for origin in chunk_origins:
            origin_to_block[origin.day] = index
        index += 1
        offset += CONFORMAL_BLOCK_ORIGINS

    return ConformalBlockCatalog(tuple(blocks), origin_to_block)


def contributor_eligible_for_block_pool(
    *,
    contributor: ForecastOrigin,
    scoring: ForecastOrigin,
    catalog: ConformalBlockCatalog,
) -> bool:
    """Whether ``contributor`` may supply scores when calibrating at ``scoring``.

    Eligible contributors lie strictly before ``scoring`` (enforced downstream) and either:

    1. Share the scoring origin's block, or
    2. Belong to any **earlier** block that is **calendar-consecutive complete** (14 daily
       origins with no internal calendar gaps).
    """

    scoring_block = catalog.block_for(scoring)
    contributor_block = catalog.block_for(contributor)
    if scoring_block is None or contributor_block is None:
        return False
    if contributor_block == scoring_block:
        return True
    if contributor_block < scoring_block:
        return catalog.block(contributor_block).calendar_consecutive
    return False


def origin_calendar_lag_days(earlier: date, later: date) -> int:
    """Whole calendar days from ``earlier`` to ``later`` origin days."""

    return (later - earlier).days
