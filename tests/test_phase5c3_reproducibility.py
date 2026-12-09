"""Phase 5C.3 Step 3 tests for reproducibility verification, CSV parity, repeatability, and CLI polish."""

from __future__ import annotations

import ast
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

import pandas as pd
import pytest

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import dconn_api.services as api_services
from dconn_api.services.provenance import (
    GENERATED_JSON_FILE_MODE,
    generate_provenance_manifests,
)
from dconn_api.services.reproducibility import (
    compare_csv_tables,
    main as repro_cli_main,
    verify_reproducibility,
)


def test_reproducibility_module_independent_of_web_and_ui_frameworks():
    mod_path = _ROOT / "src" / "dconn_api" / "services" / "reproducibility.py"
    tree = ast.parse(mod_path.read_text(encoding="utf-8"))
    imported_roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported_roots.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_roots.add(node.module.split(".")[0])

    forbidden = {"fastapi", "pydantic", "streamlit", "PIL"}
    assert imported_roots.isdisjoint(forbidden), f"Unexpected imports: {imported_roots & forbidden}"


def test_step2_cli_runtime_warning_resolved_and_lazy_service_exports_preserved():
    assert "verify_reproducibility" in dir(api_services)
    assert "generate_provenance_manifests" in dir(api_services)
    assert callable(api_services.verify_reproducibility)
    assert callable(api_services.generate_provenance_manifests)

    prov_proc = subprocess.run(
        [sys.executable, "-m", "dconn_api.services.provenance", "--check", "--root", str(_ROOT)],
        cwd=str(_ROOT),
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert prov_proc.returncode == 0
    assert "RuntimeWarning" not in prov_proc.stderr
    assert "found in sys.modules" not in prov_proc.stderr

    repro_proc = subprocess.run(
        [sys.executable, "-m", "dconn_api.services.reproducibility", "--help"],
        cwd=str(_ROOT),
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert repro_proc.returncode == 0
    assert "RuntimeWarning" not in repro_proc.stderr
    assert "found in sys.modules" not in repro_proc.stderr


def test_generated_json_permission_policy_is_0644(tmp_path: Path):
    # Re-use fixture helper from Step 2 test suite cleanly
    from tests.test_phase5c3_manifest_generation import (
        _mock_git_runner,
        _mock_version_lookup,
        _seed_canonical_fixture_repo,
    )

    _seed_canonical_fixture_repo(tmp_path)
    generate_provenance_manifests(
        repo_root=tmp_path,
        timestamp_utc="2026-12-09T04:00:00Z",
        subprocess_runner=_mock_git_runner([], dirty=True),
        version_lookup=_mock_version_lookup,
    )
    assert GENERATED_JSON_FILE_MODE == 0o644
    if os.name == "posix":
        for json_file in (tmp_path / "results" / "provenance").glob("*.json"):
            assert stat.S_IMODE(json_file.stat().st_mode) == 0o644


def test_compare_csv_tables_enforces_columns_rows_nan_and_numeric_tolerances():
    base = pd.DataFrame(
        [
            {"scenario": "B0", "seed": 11, "f1": 1.0, "note": float("nan")},
            {"scenario": "B3", "seed": 11, "f1": 0.5, "note": 0.25},
        ]
    )

    # Exact & within 1e-12 passes
    within_tol = pd.DataFrame(
        [
            {"scenario": "B0", "seed": 11, "f1": 1.0 + 5e-13, "note": float("nan")},
            {"scenario": "B3", "seed": 11, "f1": 0.5 - 5e-13, "note": 0.25},
        ]
    )
    res_ok = compare_csv_tables(within_tol, base, dataset_label="tol_ok")
    assert res_ok["passed"] is True
    assert res_ok["max_abs_diff"] < 1e-12

    # Outside 1e-12 fails
    outside_tol = base.copy()
    outside_tol.loc[1, "f1"] = 0.5 + 1e-9
    res_bad_tol = compare_csv_tables(outside_tol, base, dataset_label="tol_bad")
    assert res_bad_tol["passed"] is False
    assert len(res_bad_tol["mismatches"]) == 1

    # Missing / extra row fails
    res_extra = compare_csv_tables(pd.concat([base, base.iloc[[0]]], ignore_index=True), base, dataset_label="extra_row")
    assert res_extra["passed"] is False
    assert "Row count mismatch" in res_extra["mismatches"][0]

    # Column order mismatch fails
    reordered = base[["seed", "scenario", "f1", "note"]]
    res_cols = compare_csv_tables(reordered, base, dataset_label="col_order")
    assert res_cols["passed"] is False
    assert res_cols["columns_match"] is False


def test_manifest_validation_runs_before_reproduction_and_blocks_on_invalid(tmp_path: Path):
    called_runners: list[str] = []

    def _never_called(**kwargs):
        called_runners.append("ran")
        return {"experiment_id": "x", "status": "PASS", "comparisons": []}

    missing_prov = tmp_path / "missing_provenance"
    report = verify_reproducibility(
        repo_root=_ROOT,
        provenance_dir=missing_prov,
        runner_overrides={"stage1_correlation": _never_called},
        temp_base_dir=tmp_path,
    )
    assert report["overall_status"] == "FAIL"
    assert report["provenance_integrity"]["valid"] is False
    assert report["repeatability"]["status"] == "NOT RUN"
    assert called_runners == []
    assert repro_cli_main(["--run", "--root", str(_ROOT), "--provenance-dir", str(missing_prov)]) == 1


def test_failed_reproduction_preserves_diagnostic_dir_and_returns_fail(tmp_path: Path):
    def _failing_runner(*, root: Path, work_dir: Path, manifest: dict, abs_tol: float, rel_tol: float):
        fail_out = work_dir / "stage1_correlation"
        fail_out.mkdir(parents=True, exist_ok=True)
        marker = fail_out / "repro_mismatch.csv"
        marker.write_text("scenario,f1\nB0,0.0\n", encoding="utf-8")
        return {
            "experiment_id": "stage1_correlation",
            "status": "FAIL",
            "comparisons": [{"dataset": "fake", "passed": False, "mismatches": ["Synthetic failure"]}],
        }

    report = verify_reproducibility(
        repo_root=_ROOT,
        families=("stage1_correlation",),
        preserve_failed_dir=True,
        temp_base_dir=tmp_path,
        runner_overrides={"stage1_correlation": _failing_runner},
    )
    assert report["overall_status"] == "FAIL"
    assert report["cleanup_performed"] is True
    assert report["diagnostic_dir"] is not None
    diag_path = Path(report["diagnostic_dir"])
    assert diag_path.is_dir()
    assert (diag_path / "artifacts" / "stage1_correlation" / "repro_mismatch.csv").is_file()
    # Original working temp dir was cleaned up; only diagnostic dir remains under tmp_path
    assert list(tmp_path.glob("dconn_repro_*")) == [diag_path]


def test_canonical_subset_reproducibility_parity_repeatability_and_isolation(tmp_path: Path):
    # Ensure no experiments/*.py script modules get imported during reproduction
    pre_exp_mods = {m for m in sys.modules if m.startswith("experiments.")}

    report = verify_reproducibility(
        repo_root=_ROOT,
        temp_base_dir=tmp_path,
    )

    post_exp_mods = {m for m in sys.modules if m.startswith("experiments.")}
    assert post_exp_mods == pre_exp_mods

    assert report["overall_status"] == "PASS"
    assert report["provenance_integrity"]["valid"] is True
    assert report["cleanup_performed"] is True
    assert report["diagnostic_dir"] is None
    # Temp directory must be completely cleaned up after PASS
    assert list(tmp_path.iterdir()) == []

    hist = report["historical_reproducibility"]
    assert hist["stage1_correlation"]["status"] == "PASS"
    assert hist["stage1_graph_reconstruction"]["status"] == "PASS"
    assert hist["stage4_workload_correlation"]["status"] == "PASS"
    assert hist["stage4_ttl_inference"]["status"] == "PASS"
    assert hist["stage1_figures"]["status"] == "NOT RUN"
    assert hist["stage4_figures"]["status"] == "NOT RUN"

    for family_id in (
        "stage1_correlation",
        "stage1_graph_reconstruction",
        "stage4_workload_correlation",
        "stage4_ttl_inference",
    ):
        for comp in hist[family_id]["comparisons"]:
            assert comp["passed"] is True
            assert comp["max_abs_diff"] <= 1e-12

    assert report["repeatability"]["status"] == "PASS"
    assert report["repeatability"]["byte_identical"] is True
