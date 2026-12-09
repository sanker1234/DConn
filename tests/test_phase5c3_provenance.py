"""Phase 5C.3 Step 1 unit tests for standalone provenance module and experiment registry."""

from __future__ import annotations

import ast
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
    CANONICAL_EXPERIMENT_REGISTRY,
    PROVENANCE_SCHEMA_VERSION,
    collect_environment_provenance,
    collect_git_provenance,
    compute_file_sha256,
    dumps_canonical_json,
    get_experiment_spec,
    inspect_artifact,
    inspect_csv_artifact,
    inspect_file_digest,
    inspect_png_artifact,
    list_experiment_specs,
    normalize_canonical_json_value,
)


def _png_chunk(ctype: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)


def _build_minimal_png(*, width: int = 32, height: int = 16, include_phys: bool = True) -> bytes:
    sig = b"\x89PNG\r\n\x1a\n"
    ihdr_data = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    chunks = [_png_chunk(b"IHDR", ihdr_data)]
    if include_phys:
        # 11811 px/m ~= 300 DPI (same convention Matplotlib writes)
        chunks.append(_png_chunk(b"pHYs", struct.pack(">IIB", 11811, 11811, 1)))
    raw_scanlines = b"".join(b"\x00" + (b"\xff\x00\x00" * width) for _ in range(height))
    chunks.append(_png_chunk(b"IDAT", zlib.compress(raw_scanlines)))
    chunks.append(_png_chunk(b"IEND", b""))
    return sig + b"".join(chunks)


def _seed_fake_repo(root: Path) -> None:
    (root / "src" / "dconn").mkdir(parents=True)
    (root / "src" / "dconn_api").mkdir(parents=True)
    (root / "experiments").mkdir(parents=True)
    (root / "results").mkdir(parents=True)

    (root / "pyproject.toml").write_text('[project]\nname = "dconn"\nversion = "0.1.0"\n', encoding="utf-8")
    (root / "requirements.txt").write_text("numpy==2.5.5\n", encoding="utf-8")
    (root / "src" / "dconn" / "engine.py").write_text("x = 1\n", encoding="utf-8")
    (root / "experiments" / "run_demo.py").write_text("print('demo')\n", encoding="utf-8")
    (root / "results" / "ignored.csv").write_text("a,b\n1,2\n", encoding="utf-8")


def _fake_git_runner_factory(
    *,
    is_inside: bool = True,
    commit: str = "a" * 40,
    branch: str = "dev",
    porcelain_z: str = "",
    ls_files_z: str = "pyproject.toml\0requirements.txt\0src/dconn/engine.py\0experiments/run_demo.py\0",
    diff_bytes: bytes = b"",
    missing_git: bool = False,
):
    def _runner(cmd, cwd=None, capture_output=True, text=True, check=False, timeout=15):
        if missing_git:
            raise FileNotFoundError("git executable not found")
        sub = cmd[1]
        if sub == "rev-parse" and "--is-inside-work-tree" in cmd:
            if not is_inside:
                return subprocess.CompletedProcess(cmd, 128, stdout="", stderr="fatal: not a git repository")
            return subprocess.CompletedProcess(cmd, 0, stdout="true\n", stderr="")
        if sub == "rev-parse" and cmd[2] == "HEAD":
            return subprocess.CompletedProcess(cmd, 0, stdout=f"{commit}\n", stderr="")
        if sub == "rev-parse" and "--abbrev-ref" in cmd:
            return subprocess.CompletedProcess(cmd, 0, stdout=f"{branch}\n", stderr="")
        if sub == "status":
            return subprocess.CompletedProcess(cmd, 0, stdout=porcelain_z, stderr="")
        if sub == "ls-files":
            return subprocess.CompletedProcess(cmd, 0, stdout=ls_files_z, stderr="")
        if sub == "diff":
            return subprocess.CompletedProcess(cmd, 0, stdout=diff_bytes, stderr=b"")
        raise AssertionError(f"Unexpected git command in test: {cmd}")

    return _runner


# ----------------------------------------------------------------------
# Architectural independence check
# ----------------------------------------------------------------------


def test_provenance_module_has_zero_framework_or_optional_runtime_dependencies():
    mod_path = _ROOT / "src" / "dconn_api" / "services" / "provenance.py"
    tree = ast.parse(mod_path.read_text(encoding="utf-8"))
    imported_roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported_roots.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_roots.add(node.module.split(".")[0])

    forbidden = {"fastapi", "pydantic", "streamlit", "pandas", "numpy", "matplotlib", "PIL", "dconn"}
    assert imported_roots.isdisjoint(forbidden), f"Unexpected imports: {imported_roots & forbidden}"


# ----------------------------------------------------------------------
# 1-5. Git provenance collector & deterministic source fingerprint
# ----------------------------------------------------------------------


def test_git_clean_tree_metadata(tmp_path: Path):
    _seed_fake_repo(tmp_path)
    runner = _fake_git_runner_factory()
    info = collect_git_provenance(tmp_path, subprocess_runner=runner)

    assert info["git_available"] is True
    assert info["commit_sha"] == "a" * 40
    assert info["branch"] == "dev"
    assert info["dirty"] is False
    assert info["relevant_dirty"] is False
    assert info["reproducible_from_commit_only"] is True
    assert info["dirty_tracked_files"] == []
    assert info["untracked_relevant_files"] == []
    assert info["patch_sha256"] is None
    assert len(info["source_tree_sha256"]) == 64


def test_git_dirty_tracked_modified_and_deleted_files(tmp_path: Path):
    _seed_fake_repo(tmp_path)
    (tmp_path / "src" / "dconn" / "deleted.py").unlink(missing_ok=True)
    # Include an irrelevant dirty file in results/ to confirm it is excluded from source lists
    porcelain = (
        " M src/dconn/engine.py\0"
        " D src/dconn/deleted.py\0"
        " M results/ignored.csv\0"
    )
    ls_files = (
        "pyproject.toml\0requirements.txt\0src/dconn/engine.py\0"
        "src/dconn/deleted.py\0experiments/run_demo.py\0"
    )
    diff_patch = b"diff --git a/src/dconn/engine.py b/src/dconn/engine.py\n+x=2\n"
    runner = _fake_git_runner_factory(
        porcelain_z=porcelain,
        ls_files_z=ls_files,
        diff_bytes=diff_patch,
    )

    info = collect_git_provenance(tmp_path, subprocess_runner=runner)
    assert info["dirty"] is True
    assert info["relevant_dirty"] is True
    assert info["reproducible_from_commit_only"] is False
    assert info["patch_sha256"] == hashlib.sha256(diff_patch).hexdigest()

    dirty_by_path = {entry["path"]: entry for entry in info["dirty_tracked_files"]}
    assert set(dirty_by_path.keys()) == {"src/dconn/engine.py", "src/dconn/deleted.py"}
    assert dirty_by_path["src/dconn/engine.py"]["sha256"] == hashlib.sha256(b"x = 1\n").hexdigest()
    assert dirty_by_path["src/dconn/deleted.py"]["exists"] is False
    assert dirty_by_path["src/dconn/deleted.py"]["sha256"] is None
    assert dirty_by_path["src/dconn/deleted.py"]["error"] == "deleted"


def test_git_relevant_untracked_files_captured_and_results_excluded(tmp_path: Path):
    _seed_fake_repo(tmp_path)
    untracked_script = tmp_path / "experiments" / "run_stage4_new.py"
    untracked_script.write_text("SEED = 11\n", encoding="utf-8")
    (tmp_path / "results" / "new_output.csv").write_text("col\n1\n", encoding="utf-8")
    (tmp_path / "src" / "dconn" / "__pycache__").mkdir(parents=True)
    (tmp_path / "src" / "dconn" / "__pycache__" / "engine.cpython-313.pyc").write_bytes(b"\x00\x01")

    porcelain = (
        "?? experiments/run_stage4_new.py\0"
        "?? results/new_output.csv\0"
        "?? src/dconn/__pycache__/engine.cpython-313.pyc\0"
    )
    runner = _fake_git_runner_factory(porcelain_z=porcelain)

    info = collect_git_provenance(tmp_path, subprocess_runner=runner)
    assert info["dirty"] is True
    assert info["reproducible_from_commit_only"] is False
    assert len(info["untracked_relevant_files"]) == 1
    rec = info["untracked_relevant_files"][0]
    assert rec["path"] == "experiments/run_stage4_new.py"
    assert rec["sha256"] == hashlib.sha256(b"SEED = 11\n").hexdigest()


def test_deterministic_source_tree_fingerprint_ignores_results_and_tracks_source_edits(tmp_path: Path):
    repo_a = tmp_path / "repo_a"
    repo_b = tmp_path / "repo_b"
    _seed_fake_repo(repo_a)
    _seed_fake_repo(repo_b)
    (repo_b / "results" / "extra.csv").write_text("x\n999\n", encoding="utf-8")

    fp_a = collect_git_provenance(repo_a, subprocess_runner=_fake_git_runner_factory())["source_tree_sha256"]
    fp_b = collect_git_provenance(repo_b, subprocess_runner=_fake_git_runner_factory())["source_tree_sha256"]
    assert fp_a == fp_b

    # Modifying relevant file alters fingerprint deterministically
    (repo_b / "src" / "dconn" / "engine.py").write_text("x = 2\n", encoding="utf-8")
    fp_b_changed = collect_git_provenance(repo_b, subprocess_runner=_fake_git_runner_factory())["source_tree_sha256"]
    assert fp_b_changed != fp_a


def test_missing_git_executable_and_non_git_directory_handled_cleanly(tmp_path: Path):
    _seed_fake_repo(tmp_path)

    no_exe = collect_git_provenance(tmp_path, subprocess_runner=_fake_git_runner_factory(missing_git=True))
    assert no_exe["git_available"] is False
    assert no_exe["commit_sha"] is None
    assert no_exe["reproducible_from_commit_only"] is False
    assert len(no_exe["source_tree_sha256"]) == 64
    assert "FileNotFoundError" in str(no_exe["error"])

    not_repo = collect_git_provenance(tmp_path, subprocess_runner=_fake_git_runner_factory(is_inside=False))
    assert not_repo["git_available"] is False
    assert not_repo["commit_sha"] is None
    assert not_repo["reproducible_from_commit_only"] is False
    assert not_repo["source_tree_sha256"] == no_exe["source_tree_sha256"]


# ----------------------------------------------------------------------
# 6-7. Environment collector
# ----------------------------------------------------------------------


def test_environment_collection_and_fixed_snapshot_determinism():
    env_live = collect_environment_provenance(repo_root=_ROOT)
    assert env_live["project_version"] == "0.1.0"
    assert env_live["python_version"]
    assert env_live["os_platform"]
    assert env_live["architecture"]
    assert set(env_live["dependencies"].keys()) == {
        "numpy",
        "pandas",
        "networkx",
        "simpy",
        "matplotlib",
    }
    for pkg, ver in env_live["dependencies"].items():
        assert ver != "unavailable", f"Expected installed package version for {pkg}"

    snap_a = collect_environment_provenance(
        repo_root=_ROOT,
        timestamp_utc="2026-12-09T03:00:00Z",
    )
    snap_b = collect_environment_provenance(
        repo_root=_ROOT,
        timestamp_utc="2026-12-09T03:00:00Z",
    )
    assert snap_a == snap_b


def test_missing_dependency_recorded_explicitly_without_crashing(tmp_path: Path):
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "dconn"\nversion = "0.1.0"\n', encoding="utf-8")

    def _mock_lookup(pkg: str) -> str:
        if pkg in {"dconn", "simpy", "matplotlib"}:
            raise importlib.metadata.PackageNotFoundError(pkg)
        return {"numpy": "2.5.5", "pandas": "3.1.2", "networkx": "3.7"}[pkg]

    env = collect_environment_provenance(
        repo_root=tmp_path,
        timestamp_utc="2026-12-09T03:00:00Z",
        version_lookup=_mock_lookup,
        python_version="3.13.9",
        os_platform="test-os",
        architecture="arm64",
    )
    assert env["project_version"] == "0.1.0"
    assert env["dependencies"]["numpy"] == "2.5.5"
    assert env["dependencies"]["simpy"] == "unavailable"
    assert env["dependencies"]["matplotlib"] == "unavailable"


# ----------------------------------------------------------------------
# 8-13. Artifact inspection (SHA-256, CSV, PNG, missing/unreadable)
# ----------------------------------------------------------------------


def test_compute_sha256_and_inspect_csv_and_header_only_csv(tmp_path: Path):
    csv_path = tmp_path / "results" / "sample.csv"
    csv_path.parent.mkdir(parents=True)
    raw_bytes = b"scenario,node_count,f1_score\nB0,10,1.0\nB3,10,0.5\n"
    csv_path.write_bytes(raw_bytes)

    sha, size = compute_file_sha256(csv_path, chunk_size=16)
    assert sha == hashlib.sha256(raw_bytes).hexdigest()
    assert size == len(raw_bytes)

    csv_info = inspect_csv_artifact(csv_path, root=tmp_path)
    assert csv_info["valid"] is True
    assert csv_info["path"] == "results/sample.csv"
    assert csv_info["row_count"] == 2
    assert csv_info["columns"] == ["scenario", "node_count", "f1_score"]
    assert csv_info["sha256"] == sha
    assert csv_info["size_bytes"] == len(raw_bytes)
    # Must not modify CSV bytes
    assert csv_path.read_bytes() == raw_bytes

    # Header-only CSV
    header_only = tmp_path / "header_only.csv"
    header_only.write_text("col_a,col_b,col_c\n", encoding="utf-8")
    ho_info = inspect_csv_artifact(header_only, root=tmp_path)
    assert ho_info["valid"] is True
    assert ho_info["row_count"] == 0
    assert ho_info["columns"] == ["col_a", "col_b", "col_c"]

    # 0-byte empty CSV fails validation cleanly
    zero_csv = tmp_path / "empty.csv"
    zero_csv.write_bytes(b"")
    zero_info = inspect_csv_artifact(zero_csv, root=tmp_path)
    assert zero_info["valid"] is False
    assert "empty" in str(zero_info["error"]).lower()


def test_inspect_valid_and_invalid_png_artifacts(tmp_path: Path):
    png_path = tmp_path / "fig.png"
    png_bytes = _build_minimal_png(width=640, height=360, include_phys=True)
    png_path.write_bytes(png_bytes)

    info = inspect_png_artifact(png_path, root=tmp_path)
    assert info["valid"] is True
    assert info["width"] == 640
    assert info["height"] == 360
    assert info["dpi"] == [299.9994, 299.9994]
    assert info["sha256"] == hashlib.sha256(png_bytes).hexdigest()
    assert info["size_bytes"] == len(png_bytes)

    # Not a PNG
    bad_sig = tmp_path / "bad_sig.png"
    bad_sig.write_bytes(b"not a png at all")
    assert inspect_png_artifact(bad_sig)["valid"] is False

    # Truncated mid-PNG
    trunc = tmp_path / "truncated.png"
    trunc.write_bytes(png_bytes[:-8])
    trunc_info = inspect_png_artifact(trunc)
    assert trunc_info["valid"] is False
    assert trunc_info["error"] is not None

    # Corrupt CRC
    corrupt_crc = bytearray(png_bytes)
    corrupt_crc[29] ^= 0xFF
    crc_path = tmp_path / "bad_crc.png"
    crc_path.write_bytes(bytes(corrupt_crc))
    crc_info = inspect_png_artifact(crc_path)
    assert crc_info["valid"] is False
    assert "CRC" in str(crc_info["error"])


def test_missing_and_unreadable_artifact_handling(tmp_path: Path):
    missing_path = tmp_path / "does_not_exist.csv"
    with pytest.raises(FileNotFoundError):
        compute_file_sha256(missing_path)

    digest_missing = inspect_file_digest(missing_path, root=tmp_path)
    assert digest_missing["exists"] is False
    assert digest_missing["readable"] is False
    assert digest_missing["sha256"] is None

    csv_missing = inspect_csv_artifact(missing_path, root=tmp_path)
    assert csv_missing["valid"] is False
    assert csv_missing["exists"] is False

    png_missing = inspect_artifact(tmp_path / "missing.png", root=tmp_path)
    assert png_missing["valid"] is False
    assert png_missing["exists"] is False

    # Directory-as-file triggers explicit OSError / unreadable handling
    dir_target = tmp_path / "dir.csv"
    dir_target.mkdir()
    with pytest.raises(IsADirectoryError):
        compute_file_sha256(dir_target)
    dir_info = inspect_csv_artifact(dir_target, root=tmp_path)
    assert dir_info["valid"] is False
    assert dir_info["readable"] is False

    # Unreadable file permission test when not running as root
    if hasattr(os, "geteuid") and os.geteuid() != 0:
        locked = tmp_path / "locked.csv"
        locked.write_text("a\n1\n", encoding="utf-8")
        locked.chmod(0o000)
        try:
            locked_info = inspect_csv_artifact(locked, root=tmp_path)
            assert locked_info["exists"] is True
            assert locked_info["readable"] is False
            assert locked_info["valid"] is False
            assert "PermissionError" in str(locked_info["error"])
        finally:
            locked.chmod(0o644)


# ----------------------------------------------------------------------
# 14-16. Canonical experiment metadata registry completeness & formulas
# ----------------------------------------------------------------------


def test_canonical_registry_completeness_explicit_vs_implicit_and_seed_formulas():
    specs = list_experiment_specs()
    expected_ids = [
        "stage1_correlation",
        "stage1_graph_reconstruction",
        "stage1_figures",
        "stage4_workload_correlation",
        "stage4_ttl_inference",
        "stage4_figures",
    ]
    assert [s.experiment_id for s in specs] == expected_ids
    assert set(CANONICAL_EXPERIMENT_REGISTRY.keys()) == set(expected_ids)

    for spec in specs:
        assert spec.title
        assert spec.generating_script.startswith("experiments/")
        assert len(spec.output_artifacts) >= 1
        assert spec.scenarios == ("B0", "B1", "B2", "B3")
        assert isinstance(spec.explicit_parameters, dict)
        assert isinstance(spec.implicit_defaults, dict)
        assert isinstance(spec.seed_formulas, dict)
        # Registry entries themselves must serialize strictly to canonical JSON
        serialized = dumps_canonical_json(spec)
        assert json.loads(serialized)["experiment_id"] == spec.experiment_id

    # Verify explicit vs implicit parameter & seed-formula accuracy
    s1_corr = get_experiment_spec("stage1_correlation")
    assert s1_corr.explicit_parameters["timing_seed_override"] == "1000 + seed"
    assert s1_corr.implicit_defaults["extra_edge_probability"] == 0.15
    assert s1_corr.module_defaults_comparison["run_multi_epoch_suite.timing_seed"] == 42

    s4_wl = get_experiment_spec("stage4_workload_correlation")
    assert s4_wl.explicit_parameters["num_messages"] == 6
    assert s4_wl.seed_formulas["timing_seed"] == "1000 + seed"
    assert s4_wl.seed_formulas["workload_seed"] == "2000 + seed"
    assert "varying_sources" in s4_wl.seed_formulas["effective_source_seed"]

    s4_ttl = get_experiment_spec("stage4_ttl_inference")
    assert s4_ttl.explicit_parameters["extra_edge_probability"] == 0.15
    assert s4_ttl.api_defaults_comparison["TTLInferenceCreateRequest.timing_seed"] == 1000
    assert s4_ttl.api_defaults_comparison["TTLInferenceCreateRequest.workload_seed"] == 2000
    assert s4_ttl.seed_formulas["timing_seed"] == "1000 + seed"
    assert s4_ttl.seed_formulas["workload_seed"] == "2000 + seed"

    s1_figs = get_experiment_spec("stage1_figures")
    assert len(s1_figs.input_artifacts) == 2
    assert len(s1_figs.output_artifacts) == 7

    s4_figs = get_experiment_spec("stage4_figures")
    assert len(s4_figs.input_artifacts) == 2
    assert len(s4_figs.output_artifacts) == 5

    with pytest.raises(KeyError):
        get_experiment_spec("unknown_experiment")


# ----------------------------------------------------------------------
# 17-18. Canonical JSON byte stability and non-finite / self-hash rules
# ----------------------------------------------------------------------


def test_canonical_json_byte_stability_and_non_finite_handling():
    payload_a = {
        "z_key": 1,
        "schema_version": PROVENANCE_SCHEMA_VERSION,
        "a_nested": {"b": 2, "a": 1},
        "items": ["x", "y"],
    }
    payload_b = {
        "items": ["x", "y"],
        "a_nested": {"a": 1, "b": 2},
        "schema_version": PROVENANCE_SCHEMA_VERSION,
        "z_key": 1,
    }
    out_a = dumps_canonical_json(payload_a)
    out_b = dumps_canonical_json(payload_b)
    assert out_a == out_b
    assert out_a.endswith("\n")
    assert out_a.index('"a_nested"') < out_a.index('"items"') < out_a.index('"z_key"')

    # Strict rejection of NaN/Inf by default
    for bad in (float("nan"), float("inf"), float("-inf")):
        with pytest.raises(ValueError):
            dumps_canonical_json({"metric": bad})

    # Explicit null normalization mode emits valid RFC 8259 null
    normalized = normalize_canonical_json_value(
        {"nan": float("nan"), "inf": float("inf"), "ok": 0.5},
        non_finite="null",
    )
    assert normalized == {"inf": None, "nan": None, "ok": 0.5}
    dumped_null = dumps_canonical_json({"nan": float("nan"), "ok": 0.5}, non_finite="null")
    assert "NaN" not in dumped_null
    assert json.loads(dumped_null) == {"nan": None, "ok": 0.5}

    # Self-referential hash key rejected
    with pytest.raises(ValueError):
        dumps_canonical_json({"self_sha256": "abc"})
    with pytest.raises(ValueError):
        dumps_canonical_json({"manifest_sha256": "abc"})
