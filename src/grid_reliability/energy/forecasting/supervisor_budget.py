"""Process-tree memory limits for forecasting runners (E03-M1).

No optional scientific dependencies. Receipts and probabilistic contracts import from here
so core CI can load leakage safeguards without the forecasting extra.
"""

from __future__ import annotations

MEMORY_TARGET_BYTES = 2_000_000_000
MEMORY_LIMIT_BYTES = 4_000_000_000
