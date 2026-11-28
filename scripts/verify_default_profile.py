"""Run the default profile in a disposable copy and require the documented results.

The default profile does not complete: the outage-evaluation blocker fails explicitly and
the stages that consume outage prediction are refused. This exits 0 only when that is
exactly what happens and the blocked state passes the integrity checks, so both a new
failure and a silently disappearing blocker are reported.

This is shorthand for ``verify_pipeline_integrity.py --profile local``. The repository it
is run from is never written to.
"""

from __future__ import annotations

from verify_pipeline_integrity import main

if __name__ == "__main__":
    raise SystemExit(main(["--profile", "local"]))
