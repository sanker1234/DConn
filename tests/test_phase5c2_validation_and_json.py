"""Phase 5C.2 API validation bounds, strict JSON normalization, and malformed custom-run tests."""

from __future__ import annotations

import json
import math
from pathlib import Path
import sys
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
import pandas as pd
import pytest

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from dconn_api.app import create_app
from dconn_api.schemas import (
    IdentityInvestigationCreateRequest,
    MAX_IDENTITY_EPOCHS,
    MAX_TIMING_SWEEP_EPOCHS,
    MAX_TIMING_SWEEP_TOLERANCES,
    TimingSweepCreateRequest,
)
from dconn_api.services.data_loader import (
    CUSTOM_RUNS_SUBDIR,
    DatasetBundle,
    DatasetStatus,
)
from dconn_api.stage4_data import dataframe_to_json_records, sanitize_json_value
import dconn_api.store as store_mod


def _make_custom_run_dir(tmp_path: Path, run_id: str) -> Path:
    run_dir = tmp_path / CUSTOM_RUNS_SUBDIR / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    return run_dir


# ----------------------------------------------------------------------
# 1. Backend validation bounds (epochs & tolerances)
# ----------------------------------------------------------------------


def test_identity_investigation_epoch_bounds_and_defaults(monkeypatch: pytest.MonkeyPatch):
    assert MAX_IDENTITY_EPOCHS == 24

    # Defaults remain valid
    default_req = IdentityInvestigationCreateRequest()
    assert default_req.epochs == [0, 1, 2, 3, 4]

    # Maximum allowed (24 epochs) accepted at schema & endpoint level
    epochs_24 = list(range(MAX_IDENTITY_EPOCHS))
    max_req = IdentityInvestigationCreateRequest(epochs=epochs_24)
    assert len(max_req.epochs) == 24

    app = create_app()
    client = TestClient(app)

    spy_calls: list[dict[str, object]] = []
    original_create_inv = store_mod.ResearchWorkbenchStore.create_investigation

    def _recording_create_inv(self, req):
        spy_calls.append({"epochs": list(req.epochs)})
        rec = MagicMock()
        rec.investigation_id = "inv_mock_24"
        rec.created_at = "2026-12-09T04:00:00Z"
        rec.config = req
        return rec, False

    monkeypatch.setattr(
        store_mod.ResearchWorkbenchStore, "create_investigation", _recording_create_inv
    )
    ok_resp = client.post(
        "/api/v1/identity/investigations",
        json={"node_count": 12, "seed": 42, "epochs": epochs_24},
    )
    assert ok_resp.status_code == 201
    assert len(spy_calls) == 1
    assert len(spy_calls[0]["epochs"]) == 24

    # Maximum + 1 (25 epochs) rejected with HTTP 422 BEFORE simulation executes
    monkeypatch.setattr(
        store_mod.ResearchWorkbenchStore, "create_investigation", original_create_inv
    )
    pre_calls = len(spy_calls)
    monkeypatch.setattr(
        store_mod.ResearchWorkbenchStore,
        "create_investigation",
        lambda self, req: pytest.fail("Simulation must not execute for 25 epochs"),
    )
    over_resp = client.post(
        "/api/v1/identity/investigations",
        json={"node_count": 12, "seed": 42, "epochs": list(range(MAX_IDENTITY_EPOCHS + 1))},
    )
    assert over_resp.status_code == 422
    assert len(spy_calls) == pre_calls


def test_timing_sweep_epoch_and_tolerance_bounds_and_defaults(
    monkeypatch: pytest.MonkeyPatch,
):
    assert MAX_TIMING_SWEEP_EPOCHS == 24
    assert MAX_TIMING_SWEEP_TOLERANCES == 32

    # Defaults remain valid
    default_req = TimingSweepCreateRequest()
    assert default_req.epochs == [0, 1, 2, 3, 4]
    assert len(default_req.tolerances) == 9

    epochs_24 = list(range(MAX_TIMING_SWEEP_EPOCHS))
    tolerances_32 = [round(i * 0.05, 3) for i in range(MAX_TIMING_SWEEP_TOLERANCES)]

    # Schema accepts exact maximums
    max_req = TimingSweepCreateRequest(epochs=epochs_24, tolerances=tolerances_32)
    assert len(max_req.epochs) == 24
    assert len(max_req.tolerances) == 32

    app = create_app()
    client = TestClient(app)

    accepted_payloads: list[tuple[int, int]] = []

    def _recording_create_sweep(self, req):
        accepted_payloads.append((len(req.epochs), len(req.tolerances)))
        rec = MagicMock()
        rec.sweep_id = "sweep_mock_max"
        rec.created_at = "2026-12-09T04:00:00Z"
        rec.config = req
        return rec, False

    monkeypatch.setattr(
        store_mod.ResearchWorkbenchStore, "create_sweep", _recording_create_sweep
    )
    ok_resp = client.post(
        "/api/v1/timing/sweeps",
        json={
            "node_count": 12,
            "seed": 42,
            "epochs": epochs_24,
            "tolerances": tolerances_32,
        },
    )
    assert ok_resp.status_code == 201
    assert accepted_payloads == [(24, 32)]

    # Reject epochs = 25 and tolerances = 33 BEFORE worker runs
    monkeypatch.setattr(
        store_mod.ResearchWorkbenchStore,
        "create_sweep",
        lambda self, req: pytest.fail("Sweep must not run on invalid payload"),
    )
    bad_epochs = client.post(
        "/api/v1/timing/sweeps",
        json={
            "node_count": 12,
            "seed": 42,
            "epochs": list(range(MAX_TIMING_SWEEP_EPOCHS + 1)),
            "tolerances": [0.0, 0.2],
        },
    )
    assert bad_epochs.status_code == 422

    bad_tols = client.post(
        "/api/v1/timing/sweeps",
        json={
            "node_count": 12,
            "seed": 42,
            "epochs": [0, 1, 2],
            "tolerances": [round(i * 0.05, 3) for i in range(MAX_TIMING_SWEEP_TOLERANCES + 1)],
        },
    )
    assert bad_tols.status_code == 422


# ----------------------------------------------------------------------
# 2. Strict JSON normalization helpers & endpoints
# ----------------------------------------------------------------------


def test_sanitize_json_value_and_dataframe_records_normalize_non_finite():
    raw = {
        "nan_val": float("nan"),
        "pos_inf": float("inf"),
        "neg_inf": float("-inf"),
        "pd_na": pd.NA,
        "nested": [1, float("nan"), {"ok": True, "empty": None, "ratio": 0.75}],
        "label": "B3",
    }
    normalized = sanitize_json_value(raw)
    assert normalized == {
        "nan_val": None,
        "pos_inf": None,
        "neg_inf": None,
        "pd_na": None,
        "nested": [1, None, {"ok": True, "empty": None, "ratio": 0.75}],
        "label": "B3",
    }
    # Must serialize strictly under RFC 8259 (allow_nan=False)
    dumped = json.dumps(normalized, allow_nan=False)
    assert "NaN" not in dumped and "Infinity" not in dumped

    df = pd.DataFrame(
        [
            {
                "scenario": "B3",
                "node_count": 16,
                "f1_mean": float("nan"),
                "precision_mean": float("inf"),
                "recall_mean": float("-inf"),
                "active": True,
                "note": None,
            },
            {
                "scenario": "B0",
                "node_count": 16,
                "f1_mean": 1.0,
                "precision_mean": 0.875,
                "recall_mean": 0.95,
                "active": False,
                "note": "ok",
            },
        ]
    )
    records = dataframe_to_json_records(df)
    assert records[0]["scenario"] == "B3"
    assert records[0]["node_count"] == 16
    assert records[0]["f1_mean"] is None
    assert records[0]["precision_mean"] is None
    assert records[0]["recall_mean"] is None
    assert records[0]["active"] is True
    assert records[0]["note"] is None
    assert records[1] == {
        "scenario": "B0",
        "node_count": 16,
        "f1_mean": 1.0,
        "precision_mean": 0.875,
        "recall_mean": 0.95,
        "active": False,
        "note": "ok",
    }
    json.dumps(records, allow_nan=False)


def test_legacy_dataset_endpoint_returns_strict_json_for_non_finite_values(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    summary_df = pd.DataFrame(
        [
            {
                "scenario": "B1",
                "node_count": 20,
                "timing_jitter": 0.1,
                "attack": "direct",
                "precision_mean": float("nan"),
                "precision_std": 0.0,
                "recall_mean": float("inf"),
                "recall_std": float("-inf"),
                "f1_mean": 0.0,
                "f1_std": 0.0,
                "seed_count": 5,
            }
        ]
    )
    empty_df = pd.DataFrame()
    status_ok = DatasetStatus(
        key="correlation_summary",
        label="Correlation summary",
        path=tmp_path / "correlation_study_summary.csv",
        exists=True,
        valid=True,
        row_count=1,
        columns=list(summary_df.columns),
    )
    bundle = DatasetBundle(
        results_dir=tmp_path,
        correlation_transitions=empty_df,
        correlation_seed_means=empty_df,
        correlation_summary=summary_df,
        graph_runs=empty_df,
        graph_summary=empty_df,
        statuses={"correlation_summary": status_ok},
        figures=[],
    )
    monkeypatch.setattr(sys.modules["dconn_api.app"], "load_all_datasets", lambda: bundle)

    client = TestClient(create_app())
    resp = client.get("/api/v1/datasets/correlation_summary")
    assert resp.status_code == 200
    assert "NaN" not in resp.text
    assert "Infinity" not in resp.text

    parsed = json.loads(resp.text)
    assert len(parsed["rows"]) == 1
    row = parsed["rows"][0]
    assert row["scenario"] == "B1"
    assert row["node_count"] == 20
    assert row["precision_mean"] is None
    assert row["recall_mean"] is None
    assert row["recall_std"] is None
    assert math.isclose(row["timing_jitter"], 0.1)


def test_custom_run_endpoint_returns_strict_json_including_nan_inf_cells(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(store_mod, "DEFAULT_RESULTS_DIR", tmp_path)
    run_id = "custom_correlation_20261209T040000Z_strict"
    run_dir = _make_custom_run_dir(tmp_path, run_id)

    # Write metadata containing non-standard NaN/Infinity tokens alongside valid values
    (run_dir / "metadata.json").write_text(
        '{"run_id": "custom_correlation_20261209T040000Z_strict", "tag": "t", "bad_float": NaN, "limit": Infinity}',
        encoding="utf-8",
    )
    pd.DataFrame(
        [
            {
                "scenario": "B2",
                "node_count": 12,
                "f1_mean": float("nan"),
                "precision_mean": float("inf"),
                "recall_mean": 0.5,
            }
        ]
    ).to_csv(run_dir / "summary.csv", index=False)
    pd.DataFrame(
        [
            {
                "scenario": "B2",
                "node_count": 12,
                "seed": 7,
                "f1_score": float("-inf"),
                "precision": 0.75,
            }
        ]
    ).to_csv(run_dir / "transitions.csv", index=False)

    client = TestClient(create_app())
    resp = client.get(f"/api/v1/studies/custom/{run_id}")
    assert resp.status_code == 200
    assert "NaN" not in resp.text
    assert "Infinity" not in resp.text

    payload = json.loads(resp.text)
    assert payload["metadata"]["tag"] == "t"
    assert payload["metadata"]["bad_float"] is None
    assert payload["metadata"]["limit"] is None
    assert payload["summary"][0]["f1_mean"] is None
    assert payload["summary"][0]["precision_mean"] is None
    assert math.isclose(payload["summary"][0]["recall_mean"], 0.5)
    assert payload["transitions"][0]["f1_score"] is None
    assert math.isclose(payload["transitions"][0]["precision"], 0.75)


# ----------------------------------------------------------------------
# 3. Malformed, missing, valid-empty, and traversal custom-run handling
# ----------------------------------------------------------------------


def _assert_no_leaked_internals(detail: str, tmp_path: Path) -> None:
    assert str(tmp_path) not in detail
    assert "/Users/" not in detail
    assert "Traceback" not in detail
    assert "EmptyDataError" not in detail
    assert "JSONDecodeError" not in detail


def test_custom_run_missing_directory_and_missing_artifacts_return_404(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(store_mod, "DEFAULT_RESULTS_DIR", tmp_path)
    client = TestClient(create_app())

    # 1. Missing run directory
    r_missing = client.get("/api/v1/studies/custom/custom_correlation_does_not_exist")
    assert r_missing.status_code == 404
    _assert_no_leaked_internals(r_missing.json()["detail"], tmp_path)

    # 2. Missing metadata.json
    run_no_meta = "custom_correlation_no_meta"
    dir_no_meta = _make_custom_run_dir(tmp_path, run_no_meta)
    pd.DataFrame([{"scenario": "B0"}]).to_csv(dir_no_meta / "summary.csv", index=False)
    pd.DataFrame([{"scenario": "B0"}]).to_csv(dir_no_meta / "transitions.csv", index=False)
    r_no_meta = client.get(f"/api/v1/studies/custom/{run_no_meta}")
    assert r_no_meta.status_code == 404
    assert "metadata.json" in r_no_meta.json()["detail"]
    _assert_no_leaked_internals(r_no_meta.json()["detail"], tmp_path)

    # 3. Missing summary.csv
    run_no_summary = "custom_correlation_no_summary"
    dir_no_summary = _make_custom_run_dir(tmp_path, run_no_summary)
    (dir_no_summary / "metadata.json").write_text('{"run_id": "x"}', encoding="utf-8")
    pd.DataFrame([{"scenario": "B0"}]).to_csv(dir_no_summary / "transitions.csv", index=False)
    r_no_summary = client.get(f"/api/v1/studies/custom/{run_no_summary}")
    assert r_no_summary.status_code == 404
    assert "summary.csv" in r_no_summary.json()["detail"]
    _assert_no_leaked_internals(r_no_summary.json()["detail"], tmp_path)

    # 4. Missing transitions.csv
    run_no_trans = "custom_correlation_no_transitions"
    dir_no_trans = _make_custom_run_dir(tmp_path, run_no_trans)
    (dir_no_trans / "metadata.json").write_text('{"run_id": "x"}', encoding="utf-8")
    pd.DataFrame([{"scenario": "B0"}]).to_csv(dir_no_trans / "summary.csv", index=False)
    r_no_trans = client.get(f"/api/v1/studies/custom/{run_no_trans}")
    assert r_no_trans.status_code == 404
    assert "transitions.csv" in r_no_trans.json()["detail"]
    _assert_no_leaked_internals(r_no_trans.json()["detail"], tmp_path)


def test_custom_run_malformed_metadata_and_csv_return_422_without_path_leaks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(store_mod, "DEFAULT_RESULTS_DIR", tmp_path)
    client = TestClient(create_app())

    # 1. Invalid JSON syntax in metadata.json
    run_bad_json = "custom_correlation_bad_json"
    dir_bad_json = _make_custom_run_dir(tmp_path, run_bad_json)
    (dir_bad_json / "metadata.json").write_text("{corrupt_json", encoding="utf-8")
    pd.DataFrame([{"scenario": "B0"}]).to_csv(dir_bad_json / "summary.csv", index=False)
    pd.DataFrame([{"scenario": "B0"}]).to_csv(dir_bad_json / "transitions.csv", index=False)
    r_bad_json = client.get(f"/api/v1/studies/custom/{run_bad_json}")
    assert r_bad_json.status_code == 422
    _assert_no_leaked_internals(r_bad_json.json()["detail"], tmp_path)

    # 2. Non-object JSON in metadata.json (array instead of dict)
    run_list_json = "custom_correlation_list_json"
    dir_list_json = _make_custom_run_dir(tmp_path, run_list_json)
    (dir_list_json / "metadata.json").write_text("[1, 2, 3]", encoding="utf-8")
    pd.DataFrame([{"scenario": "B0"}]).to_csv(dir_list_json / "summary.csv", index=False)
    pd.DataFrame([{"scenario": "B0"}]).to_csv(dir_list_json / "transitions.csv", index=False)
    r_list_json = client.get(f"/api/v1/studies/custom/{run_list_json}")
    assert r_list_json.status_code == 422
    _assert_no_leaked_internals(r_list_json.json()["detail"], tmp_path)

    # 3. 0-byte empty summary.csv
    run_zero_csv = "custom_correlation_zero_csv"
    dir_zero_csv = _make_custom_run_dir(tmp_path, run_zero_csv)
    (dir_zero_csv / "metadata.json").write_text('{"run_id": "x"}', encoding="utf-8")
    (dir_zero_csv / "summary.csv").write_text("", encoding="utf-8")
    pd.DataFrame([{"scenario": "B0"}]).to_csv(dir_zero_csv / "transitions.csv", index=False)
    r_zero_csv = client.get(f"/api/v1/studies/custom/{run_zero_csv}")
    assert r_zero_csv.status_code == 422
    _assert_no_leaked_internals(r_zero_csv.json()["detail"], tmp_path)

    # 4. Malformed / binary invalid UTF-8 CSV
    run_corrupt_csv = "custom_correlation_corrupt_csv"
    dir_corrupt_csv = _make_custom_run_dir(tmp_path, run_corrupt_csv)
    (dir_corrupt_csv / "metadata.json").write_text('{"run_id": "x"}', encoding="utf-8")
    pd.DataFrame([{"scenario": "B0"}]).to_csv(dir_corrupt_csv / "summary.csv", index=False)
    (dir_corrupt_csv / "transitions.csv").write_bytes(b"\xff\xfe\x00\x01corrupt")
    r_corrupt_csv = client.get(f"/api/v1/studies/custom/{run_corrupt_csv}")
    assert r_corrupt_csv.status_code == 422
    _assert_no_leaked_internals(r_corrupt_csv.json()["detail"], tmp_path)


def test_custom_run_valid_empty_header_csv_returns_200_and_empty_rows(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(store_mod, "DEFAULT_RESULTS_DIR", tmp_path)
    run_id = "custom_correlation_valid_empty"
    run_dir = _make_custom_run_dir(tmp_path, run_id)
    (run_dir / "metadata.json").write_text('{"run_id": "custom_correlation_valid_empty"}', encoding="utf-8")
    (run_dir / "summary.csv").write_text("scenario,node_count,f1_mean\n", encoding="utf-8")
    (run_dir / "transitions.csv").write_text("scenario,node_count,f1_score\n", encoding="utf-8")

    client = TestClient(create_app())
    resp = client.get(f"/api/v1/studies/custom/{run_id}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["summary"] == []
    assert body["transitions"] == []


def test_custom_run_rejects_path_traversal_attempts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(store_mod, "DEFAULT_RESULTS_DIR", tmp_path)
    client = TestClient(create_app())

    for bad_id in [".tmp_secret", "sub..dir", "%2e%2e%2fetc", "..%5cfoo"]:
        resp = client.get(f"/api/v1/studies/custom/{bad_id}")
        assert resp.status_code in (400, 404)
        if resp.headers.get("content-type", "").startswith("application/json"):
            detail = str(resp.json().get("detail", ""))
            _assert_no_leaked_internals(detail, tmp_path)
