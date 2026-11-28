"""E03B evaluation, the memory supervisor and a miniature end-to-end run."""
# ruff: noqa: E402  (imports must follow the optional-dependency check)

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from forecasting_support import require_forecasting_libraries, tiny_data, tiny_folds
from support import REPOSITORY_ROOT

require_forecasting_libraries()

import numpy as np

from grid_reliability.energy.forecasting import (
    evaluation,
    experiment,
    models,
    prepare,
    training,
)
from grid_reliability.energy.forecasting.splits import Fold, Horizon

sys.path.insert(0, str(REPOSITORY_ROOT / "scripts"))
import render_energy_forecasting_results as renderer
import run_energy_forecasting as supervisor

FOLDS = tiny_folds()


@pytest.fixture(scope="module")
def solar() -> prepare.TechnologyData:
    return prepare.prepare_technology(tiny_data(), "solar", FOLDS)


def test_bounds_are_reported_raw_then_clipped(solar: prepare.TechnologyData) -> None:
    view = evaluation.window(solar, FOLDS, range(12), Horizon.DAY_AHEAD)
    raw = np.zeros_like(view.actual)
    raw[0, 0, 0] = -2.0
    raw[0, 0, 1] = 11.0  # 00:30, so also the one positive value at night.
    report = evaluation.bound_report(solar, view, raw)
    assert (report["below_zero"], report["largest_below_zero_mw"]) == (1, 2.0)
    assert (report["above_capacity"], report["largest_above_capacity_mw"]) == (1, 3.0)
    assert report["night_above_zero"] == 1
    processed = evaluation.post_process(solar, raw)
    assert (processed.min(), processed.max()) == (0.0, 8.0)
    raw[0, 0, 2] = np.nan
    with pytest.raises(ValueError, match="cover every point"):
        evaluation.post_process(solar, raw)


def test_fold_scores_use_each_folds_own_scale(solar: prepare.TechnologyData) -> None:
    view = evaluation.window(solar, FOLDS, range(12), Horizon.DAY_AHEAD)
    scores = evaluation.fold_scores("m", solar, view, view.actual + 0.5)
    for index, fold in enumerate(scores.folds):
        for r, region in enumerate(solar.regions):
            assert fold[region] == pytest.approx(0.5 / solar.mase_scales[index, r])


def test_block_bootstrap_is_seeded_and_brackets_the_mean() -> None:
    constant = evaluation.block_bootstrap(np.full(30, 2.0))
    assert constant == (2.0, 2.0, 2.0)
    values = np.random.default_rng(1).normal(size=100)
    first = evaluation.block_bootstrap(values)
    assert first == evaluation.block_bootstrap(values)
    assert first[1] < first[0] < first[2]
    with pytest.raises(ValueError, match="one block"):
        evaluation.block_bootstrap(values[:13])


def test_the_supervisor_sums_only_the_child_process_tree() -> None:
    listing = "10 1 100\n11 10 200\n12 11 300\n13 1 999\n"
    assert supervisor.tree_rss_bytes(10, listing) == 600 * 1024


def test_the_supervisor_stops_a_tree_over_the_limit() -> None:
    record = supervisor.supervise(
        [sys.executable, "-c", "import time; time.sleep(30)"], threads=1, limit=1
    )
    assert record["stopped_for_memory"]
    assert record["exit_code"] == supervisor.EXIT_MEMORY_LIMIT
    assert float(str(record["seconds"])) < 20


def test_stages_require_a_passed_leakage_gate(tmp_path: Path) -> None:
    experiment.write_json(tmp_path / "leakage_gate.json", {"passed": False})
    with pytest.raises(RuntimeError, match="leakage gate has not passed"):
        experiment.require_gate(tmp_path)


def test_a_run_prepared_by_other_prediction_source_is_refused(tmp_path: Path) -> None:
    experiment.write_json(tmp_path / "run.json", {"protocol_sha256": "0" * 64})
    with pytest.raises(RuntimeError, match="Prediction source changed"):
        experiment.require_same_protocol(tmp_path)


def test_fold_statistics_cannot_be_used_for_another_fold(solar: prepare.TechnologyData) -> None:
    config = models.ModelConfig("ridge", penalty=1.0)
    with pytest.raises(ValueError, match="do not belong to this fold"):
        training.run_folds(
            solar, [config], "regional", FOLDS[1:2], Horizon.DAY_AHEAD, fold_indices=[0]
        )


def test_miniature_run_through_every_stage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Invented data, 12 two-origin folds, one configuration per family, short boosting."""

    frozen = Fold("tiny-frozen", tuple(o for fold in FOLDS for o in fold.validation))
    monkeypatch.setattr(experiment, "MONTHLY", FOLDS)
    monkeypatch.setattr(experiment, "ALL_FOLDS", (*FOLDS, frozen))
    monkeypatch.setattr(experiment, "FROZEN_INDEX", 12)
    monkeypatch.setattr(experiment, "GATE_FOLDS", (1,))
    monkeypatch.setattr(models, "BOOSTING_ITERATIONS", 3)
    original = models.configurations
    monkeypatch.setattr(experiment, "configurations", lambda f, t: original(f, t)[:1])
    monkeypatch.setattr(experiment, "load_development_data", lambda root: tiny_data())
    monkeypatch.setattr(experiment, "require_pinned_benchmark", lambda root: {})
    run = tmp_path / "run"

    experiment.stage_prepare(run, tmp_path / "unused", "test-commit")
    with pytest.raises(RuntimeError, match="already holds"):
        experiment.stage_prepare(run, tmp_path / "unused", "test-commit")
    experiment.stage_search(run, models.FAMILIES)
    units = sorted((run / "units").glob("*.json"))
    assert len(units) == 3 * 2 * 2 * 2  # technology, task, family, arm.
    stamps = {path.name: path.stat().st_mtime_ns for path in units}
    experiment.stage_search(run, models.FAMILIES)
    assert stamps == {path.name: path.stat().st_mtime_ns for path in units}

    experiment.stage_finalize(run)
    results = json.loads((run / "results.json").read_text())
    assert results["decision_sources_changed_since_prepare"] == []
    assert set(results["tasks"]) == {
        f"{t}/{task}" for t in ("demand", "solar", "wind") for task in experiment.TASKS
    }
    for task in results["tasks"].values():
        assert len(task["ladder"]) == 4
        assert len(task["methods"]) == 7
        assert len(task["frozen_diagnostic"]) == 7
    week = results["tasks"]["demand/week_ahead"]["methods"]["ridge/global"]
    assert len(week["by_lead_day"]) == 7
    day = results["tasks"]["demand/day_ahead"]["methods"]["ridge/global"]
    assert len(day["by_lead_half_hour"]) == 48
    assert set(results["net_demand"]) == set(experiment.TASKS)

    experiment.stage_verify(run, "test", refit=True)
    summary = json.loads((run / "reproducibility_test.json").read_text())["summary"]
    assert summary["reload_bit_identical"] == summary["artefacts"] == 48
    assert summary["refit_bit_identical"] == 48

    (run / "resources").mkdir()
    out = tmp_path / "tables"
    assert renderer.main(["--run", str(run), "--out", str(out)]) == 0
    text = (out / "development-results.md").read_text()
    assert "2025 was not evaluated" in text
    assert text.count("### Registered ladder") == 6
    assert json.loads((out / "evidence.json").read_text())["leakage_gate"]["passed"]

    # A changed checkpoint is not trusted.
    path = next((run / "units").glob("*.npz"))
    path.write_bytes(path.read_bytes() + b"0")
    with pytest.raises(RuntimeError, match="Missing or stale"):
        experiment.load_unit(
            run, path.stem, json.loads((run / "run.json").read_text())["protocol_sha256"]
        )
