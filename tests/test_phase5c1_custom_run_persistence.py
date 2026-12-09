"""Phase 5C.1 collision-resistant and atomic custom-run persistence tests."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import threading

from fastapi.testclient import TestClient
import pandas as pd
import pytest

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from dconn_api.app import create_app
import dconn_api.services.data_loader as api_data_loader
from dconn_api.services.data_loader import (
    CUSTOM_RUNS_SUBDIR,
    discover_custom_runs,
    save_custom_experiment_run,
)
import dconn_api.store as store_mod
from dconn_api.store import ResearchWorkbenchStore


class _FixedDateTime:
    @staticmethod
    def now(_tz=None):
        return datetime(2026, 12, 9, 3, 0, 0, tzinfo=timezone.utc)


def test_same_utc_second_saves_produce_distinct_collision_resistant_ids(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(api_data_loader, "datetime", _FixedDateTime)

    run_dir_a = save_custom_experiment_run(
        pd.DataFrame({"scenario": ["B0"], "f1_mean": [1.0]}),
        pd.DataFrame({"scenario": ["B0"], "f1_score": [1.0]}),
        config={"tag": "first", "node_counts": [10], "seeds": [11]},
        results_dir=tmp_path,
    )
    run_dir_b = save_custom_experiment_run(
        pd.DataFrame({"scenario": ["B3"], "f1_mean": [0.25]}),
        pd.DataFrame({"scenario": ["B3"], "f1_score": [0.25]}),
        config={"tag": "second", "node_counts": [16], "seeds": [22]},
        results_dir=tmp_path,
    )

    assert run_dir_a.name.startswith("custom_correlation_20261209T030000Z_")
    assert run_dir_b.name.startswith("custom_correlation_20261209T030000Z_")
    assert run_dir_a.name != run_dir_b.name
    assert run_dir_a != run_dir_b

    discovered = discover_custom_runs(results_dir=tmp_path)
    assert len(discovered) == 2
    by_id = {item["run_id"]: item for item in discovered}
    assert set(by_id.keys()) == {run_dir_a.name, run_dir_b.name}
    assert by_id[run_dir_a.name]["tag"] == "first"
    assert by_id[run_dir_b.name]["tag"] == "second"


def test_concurrent_same_second_saves_and_jobs_preserve_independent_outputs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(api_data_loader, "datetime", _FixedDateTime)
    monkeypatch.setattr(store_mod, "DEFAULT_RESULTS_DIR", tmp_path)

    barrier = threading.Barrier(2)

    def _run_and_save(tag: str) -> tuple[str, float]:
        val = 1.0 if tag == "run_alpha" else 0.125
        summary = pd.DataFrame({"scenario": ["B0"], "f1_mean": [val]})
        transitions = pd.DataFrame({"scenario": ["B0"], "f1_score": [val], "tag": [tag]})
        barrier.wait(timeout=5.0)
        out_dir = save_custom_experiment_run(
            summary_df=summary,
            transitions_df=transitions,
            config={"tag": tag, "node_counts": [10], "seeds": [11]},
            results_dir=tmp_path,
        )
        return out_dir.name, val

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(_run_and_save, ["run_alpha", "run_beta"]))

    assert len({r[0] for r in results}) == 2
    discovered = discover_custom_runs(results_dir=tmp_path)
    assert len(discovered) == 2

    for run_id, expected_val in results:
        run_dir = tmp_path / CUSTOM_RUNS_SUBDIR / run_id
        summary_df = pd.read_csv(run_dir / "summary.csv")
        transitions_df = pd.read_csv(run_dir / "transitions.csv")
        metadata = json.loads((run_dir / "metadata.json").read_text(encoding="utf-8"))
        assert summary_df["f1_mean"].iloc[0] == pytest.approx(expected_val)
        assert transitions_df["f1_score"].iloc[0] == pytest.approx(expected_val)
        assert metadata["run_id"] == run_id

    # End-to-end store worker completion with deterministic barrier + same UTC second
    worker_barrier = threading.Barrier(2)

    def _stub_study(**kwargs):
        n = kwargs["node_counts"][0]
        worker_barrier.wait(timeout=5.0)
        val = float(n)
        return (
            pd.DataFrame({"scenario": ["B0"], "node_count": [n], "f1_mean": [val]}),
            pd.DataFrame({"scenario": ["B0"], "node_count": [n], "f1_score": [val]}),
        )

    monkeypatch.setattr(store_mod, "run_custom_correlation_study", _stub_study)
    app = create_app()
    client = TestClient(app)

    j1 = client.post(
        "/api/v1/studies/custom",
        json={"node_counts": [10], "seeds": [11], "timing_jitters": [0.0], "epochs": [0, 1]},
    ).json()["job_id"]
    j2 = client.post(
        "/api/v1/studies/custom",
        json={"node_counts": [12], "seeds": [11], "timing_jitters": [0.0], "epochs": [0, 1]},
    ).json()["job_id"]

    completed_run_ids: dict[int, str] = {}
    for _ in range(5000):
        for idx, jid in ((10, j1), (12, j2)):
            if idx in completed_run_ids:
                continue
            body = client.get(f"/api/v1/studies/jobs/{jid}").json()
            assert body["state"] != "failed"
            if body["state"] == "completed":
                completed_run_ids[idx] = body["run_id"]
        if len(completed_run_ids) == 2:
            break

    assert completed_run_ids[10] != completed_run_ids[12]
    detail_10 = client.get(f"/api/v1/studies/custom/{completed_run_ids[10]}").json()
    detail_12 = client.get(f"/api/v1/studies/custom/{completed_run_ids[12]}").json()
    assert detail_10["summary"][0]["node_count"] == 10
    assert detail_12["summary"][0]["node_count"] == 12


def test_atomic_persistence_cleans_up_temp_dir_on_failure_and_leaves_no_partial_run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    custom_root = tmp_path / CUSTOM_RUNS_SUBDIR

    def _boom_json(*args, **kwargs):
        raise OSError("Simulated metadata write failure")

    monkeypatch.setattr(api_data_loader.json, "dump", _boom_json)

    with pytest.raises(OSError, match="Simulated metadata write failure"):
        save_custom_experiment_run(
            pd.DataFrame({"scenario": ["B0"], "f1_mean": [1.0]}),
            pd.DataFrame({"scenario": ["B0"], "f1_score": [1.0]}),
            config={"node_counts": [10]},
            results_dir=tmp_path,
        )

    assert discover_custom_runs(results_dir=tmp_path) == []
    assert list(custom_root.iterdir()) == []


def test_forced_destination_collision_never_overwrites_existing_run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(api_data_loader, "datetime", _FixedDateTime)
    monkeypatch.setattr(api_data_loader, "_new_custom_run_suffix", lambda: "fixed001")

    existing_dir = save_custom_experiment_run(
        pd.DataFrame({"scenario": ["B0"], "f1_mean": [0.99]}),
        pd.DataFrame({"scenario": ["B0"], "f1_score": [0.99]}),
        config={"marker": "original"},
        results_dir=tmp_path,
    )

    with pytest.raises(FileExistsError):
        save_custom_experiment_run(
            pd.DataFrame({"scenario": ["B0"], "f1_mean": [0.01]}),
            pd.DataFrame({"scenario": ["B0"], "f1_score": [0.01]}),
            config={"marker": "overwrite_attempt"},
            results_dir=tmp_path,
        )

    # Original run files remain intact and no temp directories linger
    summary_df = pd.read_csv(existing_dir / "summary.csv")
    assert summary_df["f1_mean"].iloc[0] == pytest.approx(0.99)
    meta = json.loads((existing_dir / "metadata.json").read_text(encoding="utf-8"))
    assert meta["marker"] == "original"
    entries = list((tmp_path / CUSTOM_RUNS_SUBDIR).iterdir())
    assert entries == [existing_dir]


def test_staging_hidden_dirs_ignored_by_discovery_and_rejected_by_resolver(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(store_mod, "DEFAULT_RESULTS_DIR", tmp_path)
    custom_root = tmp_path / CUSTOM_RUNS_SUBDIR
    staging = custom_root / ".tmp_custom_correlation_20261209T030000Z_abc12345"
    staging.mkdir(parents=True, exist_ok=True)
    (staging / "summary.csv").write_text("scenario,f1_mean\nB0,1.0\n", encoding="utf-8")
    (staging / "transitions.csv").write_text("scenario,f1_score\nB0,1.0\n", encoding="utf-8")
    (staging / "metadata.json").write_text('{"run_id": "staging"}', encoding="utf-8")

    assert discover_custom_runs(results_dir=tmp_path) == []
    with pytest.raises(ValueError, match="Invalid custom run identifier"):
        ResearchWorkbenchStore.resolve_custom_run_dir(staging.name)
