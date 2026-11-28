# Operational Runbook

Run the full local demonstration:

```bash
make assistant-demo
```

The assistant runs only after current, successful upstream runs exist; otherwise it
exits 6. In the default profile it is currently refused because outage prediction and
reliability are blocked. A `--query` run replaces the current response file and run, so rebuild with the
fixture before reporting.

Run the assistant against existing evidence:

```bash
python3 -m grid_reliability.genai.pipeline --config configs/genai_assistant.yaml
```

Outputs are written under `outputs/genai/` and reports under
`reports/genai/<run_id>/`. Responses support human review only.
