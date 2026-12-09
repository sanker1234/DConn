"""Phase 5A regression, resource protection, caching, decoupling, and ordering tests."""

from __future__ import annotations

import ast
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
import sys
import threading
import time

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from fastapi.testclient import TestClient
import pandas as pd
import pytest

import dashboard.services.analytics as dash_analytics
import dashboard.services.data_loader as dash_data_loader
import dashboard.services.simulation_service as dash_sim
from dconn_api.app import create_app
from dconn_api.sanitizer import project_observer_identity_investigation
from dconn_api.schemas import (
    IdentityInvestigationCreateRequest,
    MAX_CUSTOM_STUDY_EPOCHS,
    MAX_CUSTOM_STUDY_GRID_STEPS,
    MAX_CUSTOM_STUDY_JITTERS,
    MAX_CUSTOM_STUDY_NODE_COUNTS,
    MAX_CUSTOM_STUDY_SEEDS,
)
import dconn_api.services.analytics as api_analytics
import dconn_api.services.data_loader as api_data_loader
import dconn_api.services.simulation_service as api_sim
from dconn_api.stage4_data import (
    STAGE4_RESULTS_DIR,
    clear_stage4_dataset_cache,
    load_stage4_dataset_df,
    query_stage4_dataset,
)
import dconn_api.store as store_mod
from dconn_api.store import ResearchWorkbenchStore


# ---------------------------------------------------------------------------
# 1. Custom study workload resource limits
# ---------------------------------------------------------------------------


def test_custom_study_workload_limits_enforced():
    client = TestClient(create_app())

    # Oversized grid: 5 * 5 * 3 = 75 > 60
    r_grid = client.post(
        "/api/v1/studies/custom",
        json={
            "node_counts": [10, 12, 14, 16, 18],
            "seeds": [1, 2, 3, 4, 5],
            "timing_jitters": [0.0, 0.1, 0.2],
            "epochs": [0, 1, 2],
        },
    )
    assert r_grid.status_code == 422

    # Oversized node_counts (> MAX_CUSTOM_STUDY_NODE_COUNTS)
    r_nodes = client.post(
        "/api/v1/studies/custom",
        json={
            "node_counts": list(range(10, 10 + MAX_CUSTOM_STUDY_NODE_COUNTS + 1)),
            "seeds": [11],
            "timing_jitters": [0.0],
        },
    )
    assert r_nodes.status_code == 422

    # Oversized seeds (> MAX_CUSTOM_STUDY_SEEDS)
    r_seeds = client.post(
        "/api/v1/studies/custom",
        json={
            "node_counts": [10],
            "seeds": list(range(1, MAX_CUSTOM_STUDY_SEEDS + 2)),
            "timing_jitters": [0.0],
        },
    )
    assert r_seeds.status_code == 422

    # Oversized timing_jitters (> MAX_CUSTOM_STUDY_JITTERS)
    r_jitters = client.post(
        "/api/v1/studies/custom",
        json={
            "node_counts": [10],
            "seeds": [11],
            "timing_jitters": [round(i * 0.02, 2) for i in range(MAX_CUSTOM_STUDY_JITTERS + 1)],
        },
    )
    assert r_jitters.status_code == 422

    # Oversized epochs (> MAX_CUSTOM_STUDY_EPOCHS)
    r_epochs = client.post(
        "/api/v1/studies/custom",
        json={
            "node_counts": [10],
            "seeds": [11],
            "timing_jitters": [0.0],
            "epochs": list(range(MAX_CUSTOM_STUDY_EPOCHS + 1)),
        },
    )
    assert r_epochs.status_code == 422


def test_custom_study_within_bounds_accepted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(store_mod, "DEFAULT_RESULTS_DIR", tmp_path)
    monkeypatch.setattr(
        store_mod,
        "run_custom_correlation_study",
        lambda **kwargs: (
            pd.DataFrame({"scenario": ["B0"], "f1_mean": [1.0]}),
            pd.DataFrame({"scenario": ["B0"], "f1_score": [1.0]}),
        ),
    )

    # 3 * 5 * 2 = 30 <= MAX_CUSTOM_STUDY_GRID_STEPS (60)
    app = create_app()
    client = TestClient(app)
    resp = client.post(
        "/api/v1/studies/custom",
        json={
            "node_counts": [10, 12, 14],
            "seeds": [1, 2, 3, 4, 5],
            "timing_jitters": [0.0, 0.1],
            "epochs": [0, 1, 2],
        },
    )
    assert resp.status_code == 202
    job_id = resp.json()["job_id"]
    assert resp.json()["total_steps"] == 30
    assert MAX_CUSTOM_STUDY_GRID_STEPS == 60

    deadline = time.time() + 5.0
    while time.time() < deadline:
        poll = client.get(f"/api/v1/studies/jobs/{job_id}")
        assert poll.status_code == 200
        if poll.json()["state"] == "completed":
            break
        time.sleep(0.02)
    assert client.get(f"/api/v1/studies/jobs/{job_id}").json()["state"] == "completed"


# ---------------------------------------------------------------------------
# 2. Bounded job retention & error sanitization & thread safety
# ---------------------------------------------------------------------------


def test_job_store_retains_active_jobs_and_evicts_oldest_finished(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(store_mod, "DEFAULT_RESULTS_DIR", tmp_path)

    gate_active = threading.Event()
    active_started = threading.Event()

    def _stub_study(**kwargs):
        if kwargs.get("ttl") == 9:
            active_started.set()
            gate_active.wait(timeout=5.0)
        return (
            pd.DataFrame({"scenario": ["B0"], "f1_mean": [1.0]}),
            pd.DataFrame({"scenario": ["B0"], "f1_score": [1.0]}),
        )

    monkeypatch.setattr(store_mod, "run_custom_correlation_study", _stub_study)
    store = ResearchWorkbenchStore(max_entries=16, max_jobs=3)

    from dconn_api.schemas import CustomStudyCreateRequest

    # Start 2 finished jobs first
    req_fast = CustomStudyCreateRequest(node_counts=[10], seeds=[1], timing_jitters=[0.0], epochs=[0, 1], ttl=5)
    j1 = store.start_custom_study(req_fast)
    j2 = store.start_custom_study(req_fast)

    for jid in (j1.job_id, j2.job_id):
        deadline = time.time() + 5.0
        while time.time() < deadline:
            cur = store.get_job(jid)
            if cur is not None and cur.state == "completed":
                break
            time.sleep(0.01)

    # Start 1 slow active job (ttl=9) that stays running
    req_slow = CustomStudyCreateRequest(node_counts=[10], seeds=[1], timing_jitters=[0.0], epochs=[0, 1], ttl=9)
    j_active = store.start_custom_study(req_slow)
    assert active_started.wait(timeout=5.0)

    # Submit 2 more fast jobs: capacity=3 should evict oldest completed j1 & j2, NEVER j_active!
    j4 = store.start_custom_study(req_fast)
    j5 = store.start_custom_study(req_fast)
    for jid in (j4.job_id, j5.job_id):
        deadline = time.time() + 5.0
        while time.time() < deadline:
            cur = store.get_job(jid)
            if cur is not None and cur.state == "completed":
                break
            time.sleep(0.01)

    # Active job is STILL present and running
    active_state = store.get_job(j_active.job_id)
    assert active_state is not None
    assert active_state.state in ("queued", "running")

    # Oldest completed jobs were evicted -> polling returns None
    assert store.get_job(j1.job_id) is None
    assert store.get_job(j2.job_id) is None

    # Now exceed capacity purely with multiple active jobs -> none of them may be evicted!
    j_active_2 = store.start_custom_study(req_slow)
    j_active_3 = store.start_custom_study(req_slow)
    j_active_4 = store.start_custom_study(req_slow)
    for aid in (j_active.job_id, j_active_2.job_id, j_active_3.job_id, j_active_4.job_id):
        assert store.get_job(aid) is not None

    # Release slow jobs and verify remaining jobs settle cleanly
    gate_active.set()
    for aid in (j_active.job_id, j_active_2.job_id, j_active_3.job_id, j_active_4.job_id):
        deadline = time.time() + 5.0
        while time.time() < deadline:
            cur = store.get_job(aid)
            if cur is None or cur.state == "completed":
                break
            time.sleep(0.01)


def test_evicted_job_returns_404_via_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(store_mod, "DEFAULT_RESULTS_DIR", tmp_path)
    monkeypatch.setattr(
        store_mod,
        "run_custom_correlation_study",
        lambda **kwargs: (
            pd.DataFrame({"scenario": ["B0"], "f1_mean": [1.0]}),
            pd.DataFrame({"scenario": ["B0"], "f1_score": [1.0]}),
        ),
    )
    import sys

    app_mod = sys.modules["dconn_api.app"]
    monkeypatch.setattr(app_mod, "ResearchWorkbenchStore", lambda: ResearchWorkbenchStore(max_entries=16, max_jobs=2))
    app = create_app()
    client = TestClient(app)
    job_ids: list[str] = []
    for _ in range(3):
        r = client.post(
            "/api/v1/studies/custom",
            json={"node_counts": [10], "seeds": [1], "timing_jitters": [0.0], "epochs": [0, 1]},
        )
        assert r.status_code == 202
        jid = r.json()["job_id"]
        job_ids.append(jid)
        deadline = time.time() + 5.0
        while time.time() < deadline:
            res = client.get(f"/api/v1/studies/jobs/{jid}")
            if res.status_code == 200 and res.json()["state"] == "completed":
                break
            time.sleep(0.01)

    # Oldest completed job (job_ids[0]) was evicted -> API returns 404
    assert client.get(f"/api/v1/studies/jobs/{job_ids[0]}").status_code == 404
    # Most recent job remains retained -> API returns 200
    assert client.get(f"/api/v1/studies/jobs/{job_ids[-1]}").status_code == 200


def test_concurrent_job_submissions_thread_safe(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(store_mod, "DEFAULT_RESULTS_DIR", tmp_path)
    monkeypatch.setattr(
        store_mod,
        "run_custom_correlation_study",
        lambda **kwargs: (
            pd.DataFrame({"scenario": ["B0"], "f1_mean": [1.0]}),
            pd.DataFrame({"scenario": ["B0"], "f1_score": [1.0]}),
        ),
    )
    store = ResearchWorkbenchStore(max_entries=32, max_jobs=5)
    from dconn_api.schemas import CustomStudyCreateRequest

    req = CustomStudyCreateRequest(node_counts=[10], seeds=[1], timing_jitters=[0.0], epochs=[0, 1])

    def _submit_and_poll(_idx: int) -> str:
        created = store.start_custom_study(req)
        store.get_job(created.job_id)
        return created.job_id

    with ThreadPoolExecutor(max_workers=8) as pool:
        job_ids = list(pool.map(_submit_and_poll, range(20)))

    assert len(set(job_ids)) == 20
    # Wait briefly for workers to complete and settle bounded job count
    time.sleep(0.3)
    with store._lock:
        assert len(store._jobs) <= 5


def test_job_error_sanitized_in_api_and_logged_server_side(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
):
    monkeypatch.setattr(store_mod, "DEFAULT_RESULTS_DIR", tmp_path)
    secret_msg = "/private/var/internal/secret_token_99123/failure"

    def _boom(**kwargs):
        raise RuntimeError(secret_msg)

    monkeypatch.setattr(store_mod, "run_custom_correlation_study", _boom)

    app = create_app()
    client = TestClient(app)

    with caplog.at_level("ERROR", logger="dconn_api.store"):
        resp = client.post(
            "/api/v1/studies/custom",
            json={"node_counts": [10], "seeds": [1], "timing_jitters": [0.0], "epochs": [0, 1]},
        )
        assert resp.status_code == 202
        job_id = resp.json()["job_id"]

        deadline = time.time() + 5.0
        payload = None
        while time.time() < deadline:
            r = client.get(f"/api/v1/studies/jobs/{job_id}")
            assert r.status_code == 200
            payload = r.json()
            if payload["state"] == "failed":
                break
            time.sleep(0.02)

    assert payload is not None
    assert payload["state"] == "failed"
    assert payload["error"] is not None
    assert secret_msg not in payload["error"]
    assert "/private/var" not in payload["error"]
    assert "secret_token" not in payload["error"]
    assert "internal server error" in payload["error"].lower()
    assert any("Custom study job" in rec.message for rec in caplog.records)


# ---------------------------------------------------------------------------
# 3. Read-only CSV caching & invalidation & defensive copies
# ---------------------------------------------------------------------------


def test_data_loader_csv_caching_invalidation_and_copy_isolation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    api_data_loader.clear_dataset_cache()

    csv_path = tmp_path / "graph_reconstruction_study_summary.csv"
    header = "attack,scenario,node_count,precision_mean,precision_std,recall_mean,recall_std,f1_mean,f1_std,jaccard_mean,jaccard_std,seed_count\n"
    csv_path.write_text(
        header + "announcement,B0,10,1.0,0.0,1.0,0.0,1.0,0.0,1.0,0.0,5\n",
        encoding="utf-8",
    )

    real_read_csv = pd.read_csv
    read_calls = 0

    def _counting_read_csv(path_arg, *args, **kwargs):
        nonlocal read_calls
        if Path(path_arg) == csv_path:
            read_calls += 1
        return real_read_csv(path_arg, *args, **kwargs)

    monkeypatch.setattr(api_data_loader.pd, "read_csv", _counting_read_csv)

    df1, status1 = api_data_loader._load_single_csv(tmp_path, "graph_summary")
    assert status1.valid is True
    assert len(df1) == 1
    assert read_calls == 1

    # Second read -> cache hit (no disk re-read)
    df2, status2 = api_data_loader._load_single_csv(tmp_path, "graph_summary")
    assert status2.valid is True
    assert read_calls == 1

    # Mutating caller's DataFrame must NOT corrupt cached copy
    df2.loc[0, "scenario"] = "MUTATED"
    df3, _ = api_data_loader._load_single_csv(tmp_path, "graph_summary")
    assert df3.loc[0, "scenario"] == "B0"
    assert read_calls == 1

    # Modifying CSV on disk changes size/mtime -> invalidates cache and reloads
    time.sleep(0.02)
    csv_path.write_text(
        header
        + "announcement,B0,10,1.0,0.0,1.0,0.0,1.0,0.0,1.0,0.0,5\n"
        + "announcement,B2,10,0.0,0.0,0.0,0.0,0.0,0.0,0.0,0.0,5\n",
        encoding="utf-8",
    )
    df4, status4 = api_data_loader._load_single_csv(tmp_path, "graph_summary")
    assert status4.valid is True
    assert len(df4) == 2
    assert read_calls == 2
    api_data_loader.clear_dataset_cache()


def test_stage4_csv_caching_invalidation_and_copy_isolation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    clear_stage4_dataset_cache()
    csv_path = tmp_path / "ttl_inference_summary.csv"
    csv_path.write_text(
        "scenario,node_count,workload_regime,attack_method,f1_mean\n"
        "B0,10,stationary,ttl_causality,0.95\n",
        encoding="utf-8",
    )

    real_read_csv = pd.read_csv
    read_calls = 0

    def _counting_read_csv(path_arg, *args, **kwargs):
        nonlocal read_calls
        if Path(path_arg) == csv_path:
            read_calls += 1
        return real_read_csv(path_arg, *args, **kwargs)

    monkeypatch.setattr(pd, "read_csv", _counting_read_csv)

    _, df1 = load_stage4_dataset_df("ttl_inference_summary", stage4_dir=tmp_path)
    _, df2 = load_stage4_dataset_df("ttl_inference_summary", stage4_dir=tmp_path)
    assert read_calls == 1

    df2.loc[0, "scenario"] = "CORRUPTED"
    _, df3 = load_stage4_dataset_df("ttl_inference_summary", stage4_dir=tmp_path)
    assert df3.loc[0, "scenario"] == "B0"
    assert read_calls == 1

    time.sleep(0.02)
    csv_path.write_text(
        "scenario,node_count,workload_regime,attack_method,f1_mean\n"
        "B0,10,stationary,ttl_causality,0.95\n"
        "B3,10,varying_sources,ttl_causality,0.85\n",
        encoding="utf-8",
    )
    _, df4 = load_stage4_dataset_df("ttl_inference_summary", stage4_dir=tmp_path)
    assert len(df4) == 2
    assert read_calls == 2
    clear_stage4_dataset_cache()


def test_stage4_real_query_filtering_unchanged_after_cache():
    clear_stage4_dataset_cache()
    first = query_stage4_dataset(
        "ttl_inference_summary",
        scenario="B3",
        node_count=10,
        attack_method="ttl_causality",
        stage4_dir=STAGE4_RESULTS_DIR,
    )
    second = query_stage4_dataset(
        "ttl_inference_summary",
        scenario="B3",
        node_count=10,
        attack_method="ttl_causality",
        stage4_dir=STAGE4_RESULTS_DIR,
    )
    assert first == second
    assert first["filtered_rows"] > 0


# ---------------------------------------------------------------------------
# 4. Architecture decoupling & legacy dashboard compatibility
# ---------------------------------------------------------------------------


def test_dconn_api_has_zero_dashboard_imports():
    api_root = Path(__file__).resolve().parents[1] / "src" / "dconn_api"
    py_files = sorted(api_root.rglob("*.py"))
    assert py_files, "Expected Python modules under src/dconn_api"

    violations: list[str] = []
    for path in py_files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "dashboard" or alias.name.startswith("dashboard."):
                        violations.append(f"{path}:{node.lineno} import {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if mod == "dashboard" or mod.startswith("dashboard."):
                    violations.append(f"{path}:{node.lineno} from {mod} import ...")

    assert violations == [], f"Forbidden dashboard imports in dconn_api: {violations}"


def test_dashboard_service_facades_reexport_dconn_api_services():
    assert dash_analytics.derive_research_findings is api_analytics.derive_research_findings
    assert dash_analytics.build_scenario_comparison_matrix is api_analytics.build_scenario_comparison_matrix
    assert dash_sim.LiveGraphSnapshot is api_sim.LiveGraphSnapshot
    assert dash_sim.run_live_graph_snapshot is api_sim.run_live_graph_snapshot
    assert dash_data_loader.DatasetBundle is api_data_loader.DatasetBundle
    assert dash_data_loader.compute_research_metadata is api_data_loader.compute_research_metadata


# ---------------------------------------------------------------------------
# 5. Deterministic Observer event ordering
# ---------------------------------------------------------------------------


@dataclass
class _FakeSimResult:
    observer_events: list[dict[str, object]]


@dataclass
class _FakeMultiRun:
    epoch_results: list[tuple[int, _FakeSimResult]]


def test_observer_equal_timestamp_events_sorted_deterministically():
    # Live B1 multi-epoch investigation (timing_jitter=0.0 yields equal-timestamp floods)
    app = create_app()
    client = TestClient(app)
    r = client.post(
        "/api/v1/identity/investigations",
        json={
            "scenario": "B1",
            "node_count": 10,
            "seed": 11,
            "epochs": [0, 1, 2],
            "ttl": 10,
            "transmission_delay": 1.0,
            "timing_jitter": 0.0,
            "timing_tolerance": 0.45,
        },
    )
    assert r.status_code in (200, 201)
    inv_id = r.json()["investigation_id"]
    obs = client.get(
        f"/api/v1/identity/investigations/{inv_id}",
        params={"perspective": "observer"},
    ).json()

    forbidden_keys = {"true_node", "real_id", "identity_mapping", "true_links", "neighbors"}
    for ep in obs["epochs"]:
        events = ep["observed_events"]
        assert len(events) > 0
        keys = [(ev["time"], ev["sender"], ev["message_id"], ev["ttl"]) for ev in events]
        assert keys == sorted(keys)
        for ev in events:
            assert set(ev.keys()) == {"sender", "message_id", "ttl", "time"}
            assert forbidden_keys.isdisjoint(ev.keys())

    # Synthetic input permutation test: reversing raw engine order leaves API projection identical
    cfg = IdentityInvestigationCreateRequest(scenario="B1", node_count=4, epochs=[0, 1])
    events_a = [
        {"sender": "ep_c", "message_id": "m2", "ttl": 8, "time": 2.0, "true_node": 2},
        {"sender": "ep_a", "message_id": "m1", "ttl": 9, "time": 2.0, "true_node": 0},
        {"sender": "ep_b", "message_id": "m1", "ttl": 9, "time": 2.0, "true_node": 1},
        {"sender": "ep_a", "message_id": "m1", "ttl": 10, "time": 1.0, "true_node": 0},
    ]
    events_b = list(reversed(events_a))

    out_a = project_observer_identity_investigation(
        investigation_id="inv_test",
        config=cfg,
        multi_run=_FakeMultiRun(epoch_results=[(0, _FakeSimResult(events_a))]),
        corr_results=[],
    )
    out_b = project_observer_identity_investigation(
        investigation_id="inv_test",
        config=cfg,
        multi_run=_FakeMultiRun(epoch_results=[(0, _FakeSimResult(events_b))]),
        corr_results=[],
    )
    assert out_a.model_dump() == out_b.model_dump()
    assert [e["sender"] for e in out_a.epochs[0].observed_events] == ["ep_a", "ep_a", "ep_b", "ep_c"]
