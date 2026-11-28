# Grounding And Citations

**No response is grounded.** Nothing verifies that quoted evidence supports an answer, so
the `GROUNDED` and `PARTIALLY_GROUNDED` statuses have been removed.

| Response status | Meaning |
| --- | --- |
| `RETRIEVED_UNVERIFIED` | An approved intent matched and extracts from its one approved file are quoted without verification |
| `INSUFFICIENT_EVIDENCE` | Unsupported request (`UNSUPPORTED_INTENT`), entity absent (`ENTITY_NOT_IN_EVIDENCE`) or no approved evidence |
| `REFUSED` | Restricted or live-status request |

`response_confidence` is not published. `grounding_coverage` and `citation_coverage` are
always zero because no claim is verified.

A citation identifies the retrieved chunk (source path, section, content hash and source
run where available). It is provenance, not proof of support. Run-generated evidence is
limited to files published by current, successful upstream runs.
