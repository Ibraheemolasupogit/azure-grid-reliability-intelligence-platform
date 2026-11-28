"""Render reviewable E03B tables from a finished run directory (standard library only).

    python scripts/render_energy_forecasting_results.py --run DIR --out docs/.../e03b

Writes ``development-results.md`` and ``evidence.json``. Every number is copied from the
run's records; nothing is recomputed or selected here.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

METHODS = (
    "persistence",
    "daily_seasonal_naive",
    "weekly_seasonal_naive",
    "ridge/regional",
    "ridge/global",
    "boosting/regional",
    "boosting/global",
)
LABELS = {
    "persistence": "Persistence",
    "daily_seasonal_naive": "Daily seasonal-naive",
    "weekly_seasonal_naive": "Weekly seasonal-naive",
    "ridge/regional": "Ridge, regional",
    "ridge/global": "Ridge, pooled",
    "boosting/regional": "Boosting, regional",
    "boosting/global": "Boosting, pooled",
}
TASKS = tuple(
    f"{technology}/{task}"
    for technology in ("demand", "solar", "wind")
    for task in ("day_ahead", "week_ahead")
)


def number(value: Any, digits: int = 3) -> str:
    return "undefined" if value is None else f"{value:.{digits}f}"


def table(header: Sequence[str], rows: Iterable[Sequence[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join(lines)


def label(name: str) -> str:
    return LABELS.get(name, name)


def selection_table(results: dict[str, Any]) -> str:
    rows = []
    for key in TASKS:
        task = results["tasks"][key]
        best = task["best_baseline"]
        chosen = task["selected"]
        score = task["methods"][chosen]["primary_mase"]
        base = task["methods"][best]["primary_mase"]
        config = task["selected_config"]
        detail = _config_name(config) if config else "—"
        rows.append(
            [
                key,
                f"{label(best)} ({number(base)})",
                f"**{label(chosen)}** ({number(score)})",
                f"{100 * (1 - score / base):.1f}%",
                detail,
            ]
        )
    return table(
        ["Task", "Best baseline (MASE)", "Selected (MASE)", "MASE reduction", "Selected settings"],
        rows,
    )


def ladder_table(task: dict[str, Any]) -> str:
    rows = []
    for step in task["ladder"]:
        worst = (
            "—"
            if step["worst_region_against_incumbent"] is None
            else f"{100 * step['worst_region_against_incumbent']:+.1f}% / "
            f"{100 * step['worst_region_against_regional']:+.1f}%"
        )
        rows.append(
            [
                label(step["candidate"]),
                label(step["incumbent"]),
                f"{number(step['candidate_score'])} vs {number(step['incumbent_score'])}",
                f"{100 * step['improvement']:.1f}%",
                f"{step['fold_wins']}/12",
                worst,
                "adopted" if step["adopted"] else ", ".join(step["reasons"]),
            ]
        )
    return table(
        [
            "Candidate",
            "Compared with",
            "MASE",
            "Improvement",
            "Fold wins",
            "Worst region vs current / regional",
            "Outcome",
        ],
        rows,
    )


def method_table(task: dict[str, Any]) -> str:
    rows = []
    for name in METHODS:
        method = task["methods"][name]
        relative = method["mean_rmae"]
        rows.append(
            [
                label(name),
                number(method["primary_mase"]),
                number(relative["persistence"]),
                number(relative["daily_seasonal_naive"]),
                number(relative["weekly_seasonal_naive"]),
                number(task["frozen_diagnostic"][name]["primary_mase"]),
                _config_name(method["config"]) if "config" in method else "—",
            ]
        )
    return table(
        [
            "Method",
            "MASE (12 folds)",
            "rMAE vs persistence",
            "vs daily",
            "vs weekly",
            "Frozen-fit MASE",
            "Best settings",
        ],
        rows,
    )


def _config_name(config: dict[str, Any]) -> str:
    return ", ".join(f"{k}={v}" for k, v in config.items() if k != "family")


def region_table(task: dict[str, Any]) -> str:
    rows = []
    for name in METHODS:
        for region, entry in task["methods"][name]["regions"].items():
            extra = entry.get("mean_normalised_mae", entry.get("capacity_normalised_mae"))
            rows.append(
                [
                    label(name),
                    region,
                    number(entry["mae_mw"]),
                    number(entry["rmse_mw"]),
                    f"{entry['bias_mw']:+.3f}",
                    number(entry["mase"]),
                    number(extra),
                ]
            )
    return table(
        ["Method", "Region", "MAE MW", "RMSE MW", "Bias MW", "MASE", "Normalised MAE"], rows
    )


def lead_table(task: dict[str, Any], key: str) -> str:
    best, chosen = task["best_baseline"], task["selected"]
    week = "by_lead_day" in task["methods"][chosen]
    field = "by_lead_day" if week else "by_lead_half_hour"
    selected_rows = task["methods"][chosen][field]
    base_rows = task["methods"][best][field]
    if not week:
        # Four-half-hour steps keep the page readable; the full table is in the run record.
        selected_rows, base_rows = selected_rows[::4], base_rows[::4]
    unit = "Lead day" if week else "Lead half-hour"
    return table(
        [unit, f"Selected mean scaled MAE ({key})", "Best baseline", "Selected mean rMAE"],
        [
            [
                str(s["lead"]),
                number(s["mean_scaled_mae"]),
                number(b["mean_scaled_mae"]),
                number(s["mean_rmae_vs_best_baseline"]),
            ]
            for s, b in zip(selected_rows, base_rows, strict=True)
        ],
    )


def strata_table(task: dict[str, Any]) -> str:
    chosen = task["selected"]
    rows = []
    for stratum, regions in task["methods"][chosen]["strata"].items():
        values = [v for v in regions.values() if v["count"]]
        if not values:
            rows.append([stratum, "0", "—", "—", "—"])
            continue

        def mean(field: str, chosen_values: list[dict[str, Any]] = values) -> str:
            found = [v[field] for v in chosen_values]
            return "undefined" if any(x is None for x in found) else number(sum(found) / len(found))

        rows.append(
            [
                stratum,
                str(sum(v["count"] for v in values)),
                mean("scaled_mae"),
                mean("rmae_vs_best_baseline"),
                " / ".join(f"{v['bias']:+.3f}" for v in values),
            ]
        )
    return table(
        ["Stratum", "Points", "Mean scaled MAE", "Mean rMAE vs best baseline", "Bias MW by region"],
        rows,
    )


def bootstrap_table(task: dict[str, Any]) -> str:
    rows = []
    for pair, value in task["bootstrap"].items():
        first, second = pair.split(" vs ")
        interval = value["mean_scaled"]
        rows.append(
            [
                f"{label(first)} minus {label(second)}",
                f"{interval['mean']:+.4f}",
                f"[{interval['low']:+.4f}, {interval['high']:+.4f}]",
            ]
        )
    return table(["Difference in scaled absolute error", "Mean", "95% block-bootstrap"], rows)


def investigation_table(results: dict[str, Any]) -> str:
    rows = []
    for key in TASKS:
        for item in results["tasks"][key]["investigations"]:
            with_weather = [r["model_to_baseline_mae"] for r in item["regions"].values()]
            without = [
                r["without_forecast_weather_to_baseline_mae"] for r in item["regions"].values()
            ]
            rows.append(
                [
                    key,
                    label(item["method"]),
                    str(len(with_weather)),
                    f"{min(with_weather):.2f} to {max(with_weather):.2f}",
                    f"{min(without):.2f} to {max(without):.2f}",
                    item["outcome"],
                ]
            )
    if not rows:
        return "No representative model fell below half the best baseline's MAE."
    return table(
        [
            "Task",
            "Method",
            "Flagged regions",
            "MAE ratio with forecast weather",
            "Ratio without it",
            "Outcome",
        ],
        rows,
    )


def bounds_table(results: dict[str, Any]) -> str:
    rows = []
    for key in TASKS:
        for name in METHODS[3:]:
            method = results["tasks"][key]["methods"][name]
            b = method["bounds"]
            extra = (
                f"{b['night_above_zero']} of {b['night_points']} (max {b['largest_night_mw']:.3f})"
                if "night_points" in b
                else f"{b['above_summed_feeder_firm_capacity']} above firm capacity"
                if "above_summed_feeder_firm_capacity" in b
                else "—"
            )
            rows.append(
                [
                    key,
                    label(name),
                    f"{b['below_zero']} (max {b['largest_below_zero_mw']:.3f})",
                    f"{b['above_capacity']} (max {b['largest_above_capacity_mw']:.3f})",
                    extra,
                    f"{number(method['primary_mase_without_clipping'], 4)} → "
                    f"{number(method['primary_mase'], 4)}",
                    str(b["points"]),
                ]
            )
    return table(
        [
            "Task",
            "Method",
            "Raw below 0 (MW)",
            "Raw above capacity (MW)",
            "Diagnostic (solar night / demand)",
            "MASE raw → clipped",
            "Points",
        ],
        rows,
    )


def net_table(results: dict[str, Any]) -> str:
    rows = []
    for task, net in results["net_demand"].items():
        for name, method in net["methods"].items():
            relative = method["mean_rmae_vs_baselines"]
            rows.append(
                [
                    task,
                    "Selected components" if name == "selected" else label(name),
                    number(method["mean_mase"]),
                    " / ".join(number(r["mae_mw"]) for r in method["regions"].values()),
                    " / ".join(number(r["rmse_mw"]) for r in method["regions"].values()),
                    " / ".join(f"{r['bias_mw']:+.3f}" for r in method["regions"].values()),
                    number(relative["weekly_seasonal_naive"]),
                    number(relative["daily_seasonal_naive"]),
                ]
            )
    return table(
        [
            "Task",
            "Method",
            "Mean MASE",
            "MAE MW by region",
            "RMSE MW by region",
            "Bias MW by region",
            "rMAE vs weekly",
            "vs daily",
        ],
        rows,
    )


def render(results: dict[str, Any]) -> str:
    parts = [
        "# E03B Development Results (Synthetic Benchmark, 2023-2024 Only)",
        "Generated by `scripts/render_energy_forecasting_results.py`; do not edit by hand. "
        "All data is invented and forecast skill is built into it, so **nothing here is "
        "real-world accuracy**. Scores come from the same 12 folds used for tuning and "
        "selection, so they are optimistic. **2025 was not evaluated.** Lower is better; "
        "rMAE below 1 beats that baseline. Interpretation is in the "
        "[E03B record](../../../milestones/enterprise/e03b-energy-forecasting.md).",
        "## Selection",
        selection_table(results),
        "## R-07 investigations",
        investigation_table(results),
        "## Physical bounds of each family's best model",
        "Raw predictions before post-processing.",
        bounds_table(results),
        "## Derived net demand (demand minus solar minus wind)",
        "Uses each technology's selected method. Regions are listed in the order East, North, "
        "South.",
        net_table(results),
    ]
    for key in TASKS:
        task = results["tasks"][key]
        parts += [
            f"## {key}",
            f"{task['validation_origins']} origins; {task['points_per_region']} points per region.",
            "### Methods",
            method_table(task),
            "### Registered ladder",
            ladder_table(task),
            "### By region",
            region_table(task),
            "### Horizon-specific (selected method and best baseline)",
            lead_table(task, key),
            "### Strata (selected method, mean over regions)",
            strata_table(task),
            "### Paired differences (negative favours the first)",
            bootstrap_table(task),
        ]
    return "\n\n".join(parts) + "\n"


def evidence(run: Path, results: dict[str, Any]) -> dict[str, Any]:
    """Compact machine-readable record: manifest, decisions, checks and resources."""

    def read(name: str) -> Any:
        return json.loads((run / name).read_text(encoding="utf-8"))

    tasks = {}
    for key, task in results["tasks"].items():
        tasks[key] = {
            name: task[name]
            for name in (
                "best_baseline",
                "selected",
                "selected_config",
                "ladder",
                "configurations",
                "investigations",
                "frozen_diagnostic",
            )
        }
        tasks[key]["fold_mase"] = {m: v["fold_mase"] for m, v in task["methods"].items()}
        tasks[key]["representative_configs"] = {
            m: v["config"] for m, v in task["methods"].items() if "config" in v
        }
    gate = read("leakage_gate.json")
    reproducibility = {
        path.stem.removeprefix("reproducibility_"): {
            key: value
            for key, value in json.loads(path.read_text(encoding="utf-8")).items()
            if key in ("summary", "environment")
        }
        for path in sorted(run.glob("reproducibility_*.json"))
    }
    return {
        "manifest": read("run.json"),
        "protocol_sha256": results["protocol_sha256"],
        "decision_source_sha256_at_finalize": results["decision_source_sha256_at_finalize"],
        "decision_sources_changed_since_prepare": results["decision_sources_changed_since_prepare"],
        "leakage_gate": {
            "passed": gate["passed"],
            "lineage": gate["lineage"],
            "gates": [
                {
                    "technology": g["technology"],
                    "fold": g["fold"],
                    "passed": g["passed"],
                    "origins_rebuilt": g["origins_rebuilt"],
                    "model_checks": len(g["model_checks"]),
                    "identical": sum(c["identical"] for c in g["model_checks"]),
                }
                for g in gate["gates"]
            ],
        },
        "reproducibility": reproducibility,
        "artefacts": read("artefacts.json"),
        "resources": [
            {k: v for k, v in json.loads(p.read_text(encoding="utf-8")).items() if k != "command"}
            | {"stage": p.stem}
            for p in sorted((run / "resources").glob("*.json"))
        ],
        "tasks": tasks,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    results = json.loads((args.run / "results.json").read_text(encoding="utf-8"))
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "development-results.md").write_text(render(results), encoding="utf-8")
    (args.out / "evidence.json").write_text(
        json.dumps(evidence(args.run, results), indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
