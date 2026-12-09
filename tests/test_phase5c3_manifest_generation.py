"""Phase 5C.3 Step 2 tests for retrospective provenance manifests, index, validation, and CLI."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import zlib

import pytest

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from dconn_api.services.provenance import (
    PROVENANCE_SCHEMA_VERSION,
    REQUIRED_MANIFEST_FIELDS,
    RETROSPECTIVE_GENERATION_MODE,
    ensure_safe_provenance_dir,
    generate_provenance_manifests,
    list_experiment_specs,
    main as provenance_cli_main,
    validate_provenance_directory,
)


def _png_chunk(ctype: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)


def _minimal_png(width: int = 120, height: int = 80) -> bytes:
    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = _png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    phys = _png_chunk(b"pHYs", struct.pack(">IIB", 11811, 11811, 1))
    scan = b"".join(b"\x00" + (b"\x10\x20\x30" * width) for _ in range(height))
    idat = _png_chunk(b"IDAT", zlib.compress(scan))
    iend = _png_chunk(b"IEND", b"")
    return sig + ihdr + phys + idat + iend


def _seed_canonical_fixture_repo(root: Path) -> None:
    (root / "src" / "dconn").mkdir(parents=True, exist_ok=True)
    (root / "src" / "dconn_api").mkdir(parents=True, exist_ok=True)
    (root / "experiments").mkdir(parents=True, exist_ok=True)
    (root / "results" / "figures").mkdir(parents=True, exist_ok=True)
    (root / "results" / "stage4" / "figures").mkdir(parents=True, exist_ok=True)

    (root / "pyproject.toml").write_text('[project]\nname = "dconn"\nversion = "0.1.0"\n', encoding="utf-8")
    (root / "requirements.txt").write_text("numpy==2.5.5\n", encoding="utf-8")
    (root / "src" / "dconn" / "simulation.py").write_text("SIM = True\n", encoding="utf-8")
    (root / "experiments" / "run_correlation_study.py").write_text("assert False, 'Must never execute'\n", encoding="utf-8")

    csv_samples = {
        "results/correlation_study_transitions.csv": "scenario,node_count,f1_score\nB0,10,1.0\n",
        "results/correlation_study_seed_means.csv": "scenario,node_count,f1_score\nB0,10,1.0\n",
        "results/correlation_study_summary.csv": "scenario,node_count,f1_mean\nB0,10,1.0\nB3,10,0.5\n",
        "results/graph_reconstruction_study_runs.csv": "scenario,node_count,f1_score\nB0,10,1.0\n",
        "results/graph_reconstruction_study_summary.csv": "scenario,node_count,f1_mean\nB0,10,1.0\n",
        "results/stage4/workload_correlation_transitions.csv": "workload_regime,scenario,f1_score\nstationary,B3,0.49\n",
        "results/stage4/workload_correlation_seed_means.csv": "workload_regime,scenario,f1_score\nstationary,B3,0.49\n",
        "results/stage4/workload_correlation_summary.csv": "workload_regime,scenario,f1_mean\nstationary,B3,0.49\n",
        "results/stage4/ttl_inference_runs.csv": "scenario,attack_method,f1_score\nB3,ttl_causality,0.93\n",
        "results/stage4/ttl_inference_seed_means.csv": "scenario,attack_method,f1_score\nB3,ttl_causality,0.93\n",
        "results/stage4/ttl_inference_summary.csv": "scenario,attack_method,f1_mean\nB3,ttl_causality,0.93\n",
    }
    for rel, content in csv_samples.items():
        (root / rel).write_text(content, encoding="utf-8")

    png_bytes = _minimal_png(width=120, height=80)
    for spec in list_experiment_specs():
        for out_rel in spec.output_artifacts:
            if out_rel.endswith(".png"):
                (root / out_rel).write_bytes(png_bytes)


def _mock_git_runner(recorded_cmds: list[list[str]], *, dirty: bool = True):
    def _runner(cmd, cwd=None, capture_output=True, text=True, check=False, timeout=15):
        recorded_cmds.append(list(cmd))
        assert cmd[0] == "git", f"Non-git subprocess attempted: {cmd}"
        sub = cmd[1]
        if sub == "rev-parse" and "--is-inside-work-tree" in cmd:
            return subprocess.CompletedProcess(cmd, 0, stdout="true\n", stderr="")
        if sub == "rev-parse" and cmd[2] == "HEAD":
            return subprocess.CompletedProcess(cmd, 0, stdout="005ab2317351d5d1d04979e5a747ab13aff3c038\n", stderr="")
        if sub == "rev-parse" and "--abbrev-ref" in cmd:
            return subprocess.CompletedProcess(cmd, 0, stdout="dev\n", stderr="")
        if sub == "status":
            out = " M src/dconn/simulation.py\0?? experiments/run_stage4_ttl_inference.py\0" if dirty else ""
            return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")
        if sub == "ls-files":
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout="pyproject.toml\0requirements.txt\0src/dconn/simulation.py\0experiments/run_correlation_study.py\0",
                stderr="",
            )
        if sub == "diff":
            patch = b"diff --git a/src/dconn/simulation.py\n+SIM = True\n" if dirty else b""
            return subprocess.CompletedProcess(cmd, 0, stdout=patch, stderr=b"")
        raise AssertionError(f"Unexpected git command: {cmd}")

    return _runner


def _mock_version_lookup(pkg: str) -> str:
    versions = {
        "dconn": "0.1.0",
        "numpy": "2.5.5",
        "pandas": "3.1.2",
        "networkx": "3.7",
        "simpy": "4.1.2",
        "matplotlib": "3.11.2",
    }
    if pkg not in versions:
        raise importlib.metadata.PackageNotFoundError(pkg)
    return versions[pkg]


# ----------------------------------------------------------------------
# 1-9. Building, Schema, Metadata, Index, Determinism, Execution Guard
# ----------------------------------------------------------------------


def test_generate_all_six_manifests_and_index_with_historical_honesty(tmp_path: Path):
    _seed_canonical_fixture_repo(tmp_path)
    recorded_cmds: list[list[str]] = []

    res = generate_provenance_manifests(
        repo_root=tmp_path,
        timestamp_utc="2026-12-09T04:00:00Z",
        subprocess_runner=_mock_git_runner(recorded_cmds, dirty=True),
        version_lookup=_mock_version_lookup,
    )

    assert res["provenance_dir"] == "results/provenance"
    assert res["manifest_count"] == 6
    assert res["artifact_count"] == 23
    assert res["validation"]["valid"] is True
    assert all(cmd[0] == "git" for cmd in recorded_cmds)

    prov_dir = tmp_path / "results" / "provenance"
    expected_ids = [
        "stage1_correlation",
        "stage1_graph_reconstruction",
        "stage1_figures",
        "stage4_workload_correlation",
        "stage4_ttl_inference",
        "stage4_figures",
    ]
    for exp_id in expected_ids:
        m_path = prov_dir / f"{exp_id}.json"
        assert m_path.is_file()
        manifest = json.loads(m_path.read_text(encoding="utf-8"))
        for req in REQUIRED_MANIFEST_FIELDS:
            assert req in manifest, f"{exp_id} missing {req}"
        assert manifest["schema_version"] == PROVENANCE_SCHEMA_VERSION
        assert manifest["generation_mode"] == RETROSPECTIVE_GENERATION_MODE
        assert manifest["generated_at_utc"] == "2026-12-09T04:00:00Z"
        assert manifest["reproducible_from_commit_only"] is False
        assert manifest["git"]["dirty"] is True
        assert manifest["git"]["capture_role"] == "current_capture_state"
        assert manifest["git"]["historical_commit_sha"] == "unknown"
        assert manifest["environment"]["capture_role"] == "current_capture_environment"
        hist_env = manifest["environment"]["historical_execution_environment"]
        assert hist_env["original_execution_timestamp_utc"] == "not_recorded"
        assert hist_env["original_git_commit"] == "not_recorded"
        assert hist_env["original_dependency_versions"] == "not_recorded"
        assert "self_sha256" not in manifest
        assert "manifest_sha256" not in manifest

    # Verify CSV + PNG inspected fields
    s1_corr = json.loads((prov_dir / "stage1_correlation.json").read_text(encoding="utf-8"))
    summary_art = next(a for a in s1_corr["artifacts"] if a["path"] == "results/correlation_study_summary.csv")
    raw_sum = (tmp_path / "results" / "correlation_study_summary.csv").read_bytes()
    assert summary_art["file_type"] == "csv"
    assert summary_art["sha256"] == hashlib.sha256(raw_sum).hexdigest()
    assert summary_art["size_bytes"] == len(raw_sum)
    assert summary_art["row_count"] == 2
    assert summary_art["columns"] == ["scenario", "node_count", "f1_mean"]

    s4_figs = json.loads((prov_dir / "stage4_figures.json").read_text(encoding="utf-8"))
    assert len(s4_figs["input_artifacts"]) == 2
    png_art = s4_figs["artifacts"][0]
    assert png_art["file_type"] == "png"
    assert png_art["width"] == 120
    assert png_art["height"] == 80
    assert png_art["dpi"] == [299.9994, 299.9994]

    # Verify index.json hashes and artifact coverage
    idx_data = json.loads((prov_dir / "index.json").read_text(encoding="utf-8"))
    assert idx_data["manifest_count"] == 6
    assert idx_data["artifact_count"] == 23
    assert idx_data["reproducible_from_commit_only"] is False
    assert "index_sha256" not in idx_data
    for entry in idx_data["manifests"]:
        m_bytes = (tmp_path / entry["manifest_path"]).read_bytes()
        assert entry["sha256"] == hashlib.sha256(m_bytes).hexdigest()
        assert entry["size_bytes"] == len(m_bytes)


def test_deterministic_manifest_and_index_serialization_with_fixed_inputs(tmp_path: Path):
    repo_a = tmp_path / "a"
    repo_b = tmp_path / "b"
    _seed_canonical_fixture_repo(repo_a)
    _seed_canonical_fixture_repo(repo_b)

    generate_provenance_manifests(
        repo_root=repo_a,
        timestamp_utc="2026-12-09T04:00:00Z",
        subprocess_runner=_mock_git_runner([], dirty=True),
        version_lookup=_mock_version_lookup,
    )
    generate_provenance_manifests(
        repo_root=repo_b,
        timestamp_utc="2026-12-09T04:00:00Z",
        subprocess_runner=_mock_git_runner([], dirty=True),
        version_lookup=_mock_version_lookup,
    )

    for fname in [
        "stage1_correlation.json",
        "stage1_graph_reconstruction.json",
        "stage1_figures.json",
        "stage4_workload_correlation.json",
        "stage4_ttl_inference.json",
        "stage4_figures.json",
        "index.json",
    ]:
        bytes_a = (repo_a / "results" / "provenance" / fname).read_bytes()
        bytes_b = (repo_b / "results" / "provenance" / fname).read_bytes()
        assert bytes_a == bytes_b, f"Non-deterministic JSON output for {fname}"


# ----------------------------------------------------------------------
# 10-15. Failures, Tamper Detection, Atomic Cleanup, CLI Check, Path Safety
# ----------------------------------------------------------------------


def test_missing_artifact_fails_before_writing_and_detects_modified_artifact(tmp_path: Path):
    _seed_canonical_fixture_repo(tmp_path)
    missing_target = tmp_path / "results" / "stage4" / "ttl_inference_runs.csv"
    missing_target.unlink()

    with pytest.raises(FileNotFoundError):
        generate_provenance_manifests(
            repo_root=tmp_path,
            timestamp_utc="2026-12-09T04:00:00Z",
            subprocess_runner=_mock_git_runner([], dirty=True),
            version_lookup=_mock_version_lookup,
        )
    assert not (tmp_path / "results" / "provenance" / "index.json").exists()

    # Restore valid canonical repo and generate manifests
    _seed_canonical_fixture_repo(tmp_path)
    generate_provenance_manifests(
        repo_root=tmp_path,
        timestamp_utc="2026-12-09T04:00:00Z",
        subprocess_runner=_mock_git_runner([], dirty=True),
        version_lookup=_mock_version_lookup,
    )
    assert validate_provenance_directory(tmp_path)["valid"] is True

    # Modify one canonical CSV -> validation must catch SHA-256 + row_count mismatch
    corr_csv = tmp_path / "results" / "correlation_study_summary.csv"
    corr_csv.write_text("scenario,node_count,f1_mean\nB0,10,0.99\nB3,10,0.5\nB1,10,0.0\n", encoding="utf-8")
    tamper_check = validate_provenance_directory(tmp_path)
    assert tamper_check["valid"] is False
    assert any("SHA-256 mismatch" in err for err in tamper_check["errors"])
    assert any("row_count mismatch" in err for err in tamper_check["errors"])


def test_atomic_write_failure_preserves_existing_files_and_cleans_temp_files(tmp_path: Path):
    _seed_canonical_fixture_repo(tmp_path)
    generate_provenance_manifests(
        repo_root=tmp_path,
        timestamp_utc="2026-12-09T04:00:00Z",
        subprocess_runner=_mock_git_runner([], dirty=True),
        version_lookup=_mock_version_lookup,
    )
    prov_dir = tmp_path / "results" / "provenance"
    before_index = (prov_dir / "index.json").read_bytes()

    def _failing_replace(_src: Path, _dst: Path) -> None:
        raise OSError("Simulated atomic rename failure")

    with pytest.raises(OSError, match="Simulated atomic rename failure"):
        generate_provenance_manifests(
            repo_root=tmp_path,
            timestamp_utc="2026-12-09T05:00:00Z",
            subprocess_runner=_mock_git_runner([], dirty=True),
            version_lookup=_mock_version_lookup,
            replace_fn=_failing_replace,
        )

    # Zero temporary staging files remain and prior valid index.json is untouched
    leftover_tmps = list(prov_dir.glob(".tmp_*"))
    assert leftover_tmps == []
    assert (prov_dir / "index.json").read_bytes() == before_index


def test_cli_check_only_mode_and_path_write_protection(tmp_path: Path):
    _seed_canonical_fixture_repo(tmp_path)
    generate_provenance_manifests(
        repo_root=tmp_path,
        timestamp_utc="2026-12-09T04:00:00Z",
        subprocess_runner=_mock_git_runner([], dirty=True),
        version_lookup=_mock_version_lookup,
    )

    rc_ok = provenance_cli_main(["--check", "--root", str(tmp_path)])
    assert rc_ok == 0

    # Corrupt index.json with forbidden NaN -> check mode returns non-zero
    idx_path = tmp_path / "results" / "provenance" / "index.json"
    idx_path.write_text('{"manifest_count": NaN}\n', encoding="utf-8")
    rc_bad = provenance_cli_main(["--check", "--root", str(tmp_path)])
    assert rc_bad == 1

    # Protect against writing outside results/provenance/
    for bad_dir in (
        tmp_path / "results",
        tmp_path / "results" / "stage4",
        tmp_path / "results" / "figures",
        tmp_path / "src" / "dconn",
        tmp_path / "experiments",
        tmp_path,
    ):
        with pytest.raises(ValueError):
            ensure_safe_provenance_dir(tmp_path, bad_dir)

    # results/provenance is explicitly permitted
    assert ensure_safe_provenance_dir(tmp_path, tmp_path / "results" / "provenance") == (
        tmp_path / "results" / "provenance"
    ).resolve()
