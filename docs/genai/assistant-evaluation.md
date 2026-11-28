# Assistant Evaluation

`tests/fixtures/genai/questions.jsonl` checks approved intents, an unknown entity,
disabled pathways, and restricted requests including every unsafe wording reproduced in
the E00 audit. `tests/unit/test_assistant_containment.py` also checks that evasive wording
and approved phrasing with extra text never reach retrieval.

These checks test containment behaviour. They are written by the same authors as the
rules and are **not** an independent safety or grounding evaluation. No claim-support,
held-out adversarial or LLM-judge evaluation exists.
