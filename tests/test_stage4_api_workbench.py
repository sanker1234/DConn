"""Priority 1 tests for Stage 4 research dataset and figure-serving endpoints."""

from __future__ import annotations

import json
import math
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from dconn_api.app import create_app
from dconn_api.stage4_data import STAGE4_FIGURES_DIR

EXPECTED_STAGE4_DATASET_COUNTS = {
    "workload_correlation_transitions": 6720,
    "workload_correlation_seed_means": 1680,
    "workload_correlation_summary": 336,
    "ttl_inference_runs": 1500,
    "ttl_inference_seed_means": 1500,
    "ttl_inference_summary": 300,
}

EXPECTED_STAGE4_FIGURES = [
    "attack_overview_b0_to_b3.png",
    "workload_correlation_by_size.png",
    "workload_tolerance_sensitivity.png",
    "ttl_inference_targets_comparison.png",
    "ttl_ambiguity_diagnostics.png",
]


@pytest.fixture()
def client() -> TestClient:
    return TestClient(create_app())


def test_canonical_health_and_datasets_remain_unchanged(client: TestClient):
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    body = health.json()
    assert body["datasets_valid"] == 5
    assert body["datasets_total"] == 5

    canonical = client.get("/api/v1/datasets/correlation_summary", params={"scenario": "B3", "node_count": 10})
    assert canonical.status_code == 200
    assert canonical.json()["filename"] == "correlation_study_summary.csv"


def test_stage4_dataset_catalog_and_all_six_endpoints(client: TestClient):
    cat_resp = client.get("/api/v1/stage4/datasets")
    assert cat_resp.status_code == 200
    catalog = cat_resp.json()["datasets"]
    assert len(catalog) == 6
    assert {item["dataset_key"]: item["row_count"] for item in catalog} == EXPECTED_STAGE4_DATASET_COUNTS

    for key, expected_rows in EXPECTED_STAGE4_DATASET_COUNTS.items():
        resp = client.get(f"/api/v1/stage4/datasets/{key}")
        assert resp.status_code == 200
        # Ensure strict RFC 8259 JSON without Python non-standard NaN/Infinity literals
        assert "NaN" not in resp.text and "Infinity" not in resp.text
        payload = json.loads(resp.text)
        assert payload["dataset_key"] == key
        assert payload["total_rows"] == expected_rows
        assert payload["filtered_rows"] == expected_rows
        assert len(payload["rows"]) == expected_rows


def test_stage4_dataset_filtering_and_json_null_handling(client: TestClient):
    # Study A: workload_regime + attack + timing_jitter + node_count filters and null timing_tolerance
    wc_resp = client.get(
        "/api/v1/stage4/datasets/workload_correlation_summary",
        params={
            "scenario": "B3",
            "node_count": 50,
            "workload_regime": "varying_sources",
            "timing_jitter": 0.2,
        },
    )
    assert wc_resp.status_code == 200
    wc_data = wc_resp.json()
    assert wc_data["filtered_rows"] == 5  # direct, exact_traffic, exact_message_aware, approx_traffic, approx_ma
    by_atk = {r["attack"]: r for r in wc_data["rows"]}
    assert by_atk["direct"]["timing_tolerance"] is None
    assert by_atk["exact_message_aware"]["timing_tolerance"] is None
    assert by_atk["approximate_message_aware"]["timing_tolerance"] == pytest.approx(0.45)

    # Study B: announcement_only intentional blank/NaN fields serialize to JSON null
    ann_resp = client.get(
        "/api/v1/stage4/datasets/ttl_inference_runs",
        params={"scenario": "B0", "node_count": 10, "attack_method": "announcement_only"},
    )
    assert ann_resp.status_code == 200
    ann_data = ann_resp.json()
    assert ann_data["filtered_rows"] == 5  # 5 seeds
    for row in ann_data["rows"]:
        assert row["attack_method"] == "announcement_only"
        assert row["inference_mode"] == "explicit_neighbours"
        assert row["evaluation_target"] == "physical_graph_edges"
        assert row["num_messages"] is None
        assert row["timing_jitter"] is None
        assert row["max_parent_candidates"] is None
        assert row["min_delay"] is None
        assert row["max_delay"] is None
        assert row["mean_candidate_set_size"] is None
        assert row["unique_candidate_fraction"] is None

    # Study B: TTL causality filtering with inference_mode, evaluation_target, num_messages, timing_jitter
    ttl_resp = client.get(
        "/api/v1/stage4/datasets/ttl_inference_summary",
        params={
            "scenario": "B3",
            "node_count": 100,
            "attack_method": "ttl_causality",
            "inference_mode": "unique_candidate_only",
            "evaluation_target": "first_arrival_forwarding_edges",
            "num_messages": 6,
            "timing_jitter": 0.2,
        },
    )
    assert ttl_resp.status_code == 200
    ttl_data = ttl_resp.json()
    assert ttl_data["filtered_rows"] == 1
    row = ttl_data["rows"][0]
    assert row["num_messages"] == 6
    assert row["seed_count"] == 5
    assert math.isfinite(row["f1_mean"])


def test_stage4_dataset_rejects_unknown_keys_and_invalid_filters(client: TestClient):
    assert client.get("/api/v1/stage4/datasets/nonexistent_dataset").status_code == 404
    assert client.get("/api/v1/stage4/datasets/..%2Fcorrelation_summary").status_code == 404

    assert client.get(
        "/api/v1/stage4/datasets/workload_correlation_summary",
        params={"scenario": "B9"},
    ).status_code == 422

    assert client.get(
        "/api/v1/stage4/datasets/ttl_inference_summary",
        params={"evaluation_target": "invalid_target"},
    ).status_code == 422

    assert client.get(
        "/api/v1/stage4/datasets/ttl_inference_summary",
        params={"inference_mode": "invalid_mode"},
    ).status_code == 422


def test_stage4_figures_catalog_and_all_five_png_endpoints(client: TestClient):
    list_resp = client.get("/api/v1/stage4/figures")
    assert list_resp.status_code == 200
    figures = list_resp.json()["figures"]
    assert [f["filename"] for f in figures] == EXPECTED_STAGE4_FIGURES

    for fig in figures:
        assert fig["url"] == f"/api/v1/stage4/figures/{fig['filename']}"
        assert fig["title"]
        assert fig["description"]
        img_resp = client.get(fig["url"])
        assert img_resp.status_code == 200
        assert img_resp.headers["content-type"].startswith("image/png")
        assert img_resp.content[:8] == b"\x89PNG\r\n\x1a\n"
        disk_bytes = (STAGE4_FIGURES_DIR / fig["filename"]).read_bytes()
        assert img_resp.content == disk_bytes


@pytest.mark.parametrize(
    "bad_path",
    [
        "/api/v1/stage4/figures/not_a_real_figure.png",
        "/api/v1/stage4/figures/..%2Fworkload_correlation_summary.csv",
        "/api/v1/stage4/figures/..%2F..%2FREADME.md",
        "/api/v1/stage4/figures/subdir%5Cattack_overview_b0_to_b3.png",
        "/api/v1/stage4/figures/..%2F..%2Fetc%2Fpasswd",
    ],
)
def test_stage4_figure_rejects_unknown_and_path_traversal(client: TestClient, bad_path: str):
    resp = client.get(bad_path)
    assert resp.status_code in (400, 404)


def test_frontend_stage4_api_integration_files_exist_with_expected_endpoints():
    repo_root = Path(__file__).resolve().parents[1]
    client_ts = (repo_root / "frontend/src/api/client.ts").read_text(encoding="utf-8")
    explorer_tsx = (repo_root / "frontend/src/components/workspaces/timing/DataExplorerPane.tsx").read_text(encoding="utf-8")
    gallery_tsx = (repo_root / "frontend/src/components/workspaces/experiments/Stage4GalleryPane.tsx").read_text(encoding="utf-8")

    assert "/api/v1/stage4/datasets" in client_ts
    assert "/api/v1/stage4/figures" in client_ts
    assert "workload_correlation_summary" in explorer_tsx
    assert "ttl_inference_summary" in explorer_tsx
    assert "isLoading" in explorer_tsx and "error" in explorer_tsx
    assert "No rows match the active dataset filters." in explorer_tsx
    assert "fetchStage4Dataset" in gallery_tsx
    assert "workload_correlation_summary" in gallery_tsx
    assert "ttl_inference_summary" in gallery_tsx
    assert "Failed to load Stage 4 summary datasets" in gallery_tsx
    assert "fetchStage4Figures" not in gallery_tsx
