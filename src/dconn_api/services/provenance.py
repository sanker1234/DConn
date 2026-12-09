"""Standalone research provenance library and canonical experiment metadata registry.

Designed independently of FastAPI, Pydantic, Streamlit UI, and optional runtime
imaging libraries (uses Python stdlib only) while fitting cleanly inside
``dconn_api.services`` without touching core ``src/dconn/`` simulation algorithms.
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path, PurePosixPath
import platform
import re
import struct
import subprocess
import sys
import tempfile
import tomllib
from typing import Any, Callable, Iterable, Literal
import zlib

PROVENANCE_SCHEMA_VERSION = "dconn.provenance/v1"

RELEVANT_SOURCE_ROOTS: tuple[str, ...] = (
    "src/dconn",
    "src/dconn_api",
    "experiments",
    "pyproject.toml",
    "requirements.txt",
)

TRACKED_DEPENDENCY_PACKAGES: tuple[str, ...] = (
    "numpy",
    "pandas",
    "networkx",
    "simpy",
    "matplotlib",
)

_IGNORED_DIR_NAMES: frozenset[str] = frozenset({"__pycache__", ".git", ".pytest_cache"})
_IGNORED_FILE_SUFFIXES: frozenset[str] = frozenset({".pyc", ".pyo"})
_IGNORED_FILE_NAMES: frozenset[str] = frozenset({".DS_Store"})

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_HASH_CHUNK_SIZE = 65536


# ---------------------------------------------------------------------------
# Path and Digest Utilities
# ---------------------------------------------------------------------------


def to_relative_posix(path: Path | str, root: Path | str) -> str:
    """Normalize a path into a clean relative POSIX string when inside root."""
    root_path = Path(root).resolve()
    target = Path(path)
    if not target.is_absolute():
        target = root_path / target
    try:
        rel = target.resolve().relative_to(root_path)
        return PurePosixPath(rel).as_posix()
    except ValueError:
        return PurePosixPath(Path(path).as_posix()).as_posix()


def is_relevant_source_path(rel_posix_path: str) -> bool:
    """Return True iff relative POSIX path belongs to source/runner/dependency scope."""
    norm = PurePosixPath(rel_posix_path.replace("\\", "/").lstrip("./")).as_posix()
    if not norm or norm == ".":
        return False
    parts = PurePosixPath(norm).parts
    if parts[0] == "results":
        return False
    if any(part in _IGNORED_DIR_NAMES for part in parts):
        return False
    if parts[-1] in _IGNORED_FILE_NAMES or PurePosixPath(norm).suffix in _IGNORED_FILE_SUFFIXES:
        return False

    for entry in RELEVANT_SOURCE_ROOTS:
        if norm == entry or norm.startswith(f"{entry}/"):
            return True
    return False


def compute_file_sha256(path: Path | str, *, chunk_size: int = _HASH_CHUNK_SIZE) -> tuple[str, int]:
    """Stream a file in chunks and return ``(sha256_hex, size_bytes)``."""
    target = Path(path)
    if not target.exists():
        raise FileNotFoundError(f"File not found: {target}")
    if not target.is_file():
        raise IsADirectoryError(f"Expected regular file, got: {target}")

    digest = hashlib.sha256()
    total_bytes = 0
    with target.open("rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
            total_bytes += len(chunk)
    return digest.hexdigest(), total_bytes


def inspect_file_digest(path: Path | str, *, root: Path | str | None = None) -> dict[str, Any]:
    """Return structured file digest status without crashing on missing/unreadable files."""
    target = Path(path)
    display_path = to_relative_posix(target, root) if root is not None else PurePosixPath(target.as_posix()).as_posix()
    if not target.exists():
        return {
            "path": display_path,
            "exists": False,
            "readable": False,
            "sha256": None,
            "size_bytes": None,
            "error": "File does not exist",
        }
    try:
        sha256, size_bytes = compute_file_sha256(target)
        return {
            "path": display_path,
            "exists": True,
            "readable": True,
            "sha256": sha256,
            "size_bytes": size_bytes,
            "error": None,
        }
    except OSError as exc:
        return {
            "path": display_path,
            "exists": target.exists(),
            "readable": False,
            "sha256": None,
            "size_bytes": None,
            "error": f"{type(exc).__name__}: {exc}",
        }


# ---------------------------------------------------------------------------
# Git Provenance Collector
# ---------------------------------------------------------------------------


def _run_git(
    repo_root: Path,
    args: list[str],
    *,
    text: bool = True,
    runner: Callable[..., subprocess.CompletedProcess[Any]] = subprocess.run,
) -> subprocess.CompletedProcess[Any]:
    return runner(
        ["git", *args],
        cwd=str(repo_root),
        capture_output=True,
        text=text,
        check=False,
        timeout=15,
    )


def _decode_z_tokens(raw_text: str) -> list[str]:
    if not raw_text:
        return []
    return [tok for tok in raw_text.split("\0") if tok]


def _parse_porcelain_z_records(raw_text: str) -> list[tuple[str, str]]:
    """Parse ``git status --porcelain=v1 -z`` records into ``(xy, path)`` pairs."""
    if not raw_text:
        return []
    tokens = raw_text.split("\0")
    records: list[tuple[str, str]] = []
    idx = 0
    while idx < len(tokens):
        entry = tokens[idx]
        idx += 1
        if not entry or len(entry) < 4:
            continue
        xy = entry[:2]
        path_str = entry[3:]
        if "R" in xy or "C" in xy:
            # Rename/copy entries emit new path first, original path next in -z mode.
            if idx < len(tokens):
                idx += 1
        records.append((xy, PurePosixPath(path_str.replace("\\", "/")).as_posix()))
    return records


def _inspect_source_file(repo_root: Path, rel_path: str, status_code: str) -> dict[str, Any]:
    target = repo_root / rel_path
    if not target.exists():
        return {
            "path": rel_path,
            "status": status_code,
            "exists": False,
            "readable": False,
            "sha256": None,
            "size_bytes": None,
            "error": "deleted" if "D" in status_code else "missing",
        }
    try:
        sha256, size_bytes = compute_file_sha256(target)
        return {
            "path": rel_path,
            "status": status_code,
            "exists": True,
            "readable": True,
            "sha256": sha256,
            "size_bytes": size_bytes,
            "error": None,
        }
    except OSError as exc:
        return {
            "path": rel_path,
            "status": status_code,
            "exists": True,
            "readable": False,
            "sha256": None,
            "size_bytes": None,
            "error": f"{type(exc).__name__}: {exc}",
        }


def _enumerate_disk_relevant_files(repo_root: Path) -> set[str]:
    paths: set[str] = set()
    for rel_root in RELEVANT_SOURCE_ROOTS:
        candidate = repo_root / rel_root
        if not candidate.exists():
            continue
        if candidate.is_file():
            rel_posix = to_relative_posix(candidate, repo_root)
            if is_relevant_source_path(rel_posix):
                paths.add(rel_posix)
        elif candidate.is_dir():
            for file_path in candidate.rglob("*"):
                if file_path.is_file():
                    rel_posix = to_relative_posix(file_path, repo_root)
                    if is_relevant_source_path(rel_posix):
                        paths.add(rel_posix)
    return paths


def _compute_source_tree_fingerprint(
    repo_root: Path,
    tracked_files: Iterable[str],
    status_map: dict[str, str],
) -> tuple[str, list[dict[str, Any]]]:
    """Compute a deterministic SHA-256 fingerprint over relevant working-tree source files."""
    all_relevant_paths: set[str] = set()
    for p in tracked_files:
        norm = PurePosixPath(p.replace("\\", "/")).as_posix()
        if is_relevant_source_path(norm):
            all_relevant_paths.add(norm)
    for p in _enumerate_disk_relevant_files(repo_root):
        all_relevant_paths.add(p)
    for p in status_map:
        if is_relevant_source_path(p):
            all_relevant_paths.add(p)

    manifest_entries: list[dict[str, Any]] = []
    hasher = hashlib.sha256()
    for rel_path in sorted(all_relevant_paths):
        st = status_map.get(rel_path, "clean")
        info = _inspect_source_file(repo_root, rel_path, st)
        manifest_entries.append(info)
        state_token = info["sha256"] if info["sha256"] is not None else f"ERR:{info['error']}"
        hasher.update(f"{rel_path}\0{st}\0{state_token}\n".encode("utf-8"))

    return hasher.hexdigest(), manifest_entries


def collect_git_provenance(
    repo_root: Path | str,
    *,
    subprocess_runner: Callable[..., subprocess.CompletedProcess[Any]] = subprocess.run,
) -> dict[str, Any]:
    """Capture read-only Git state, relevant dirty/untracked file hashes, and tree fingerprint."""
    root = Path(repo_root).resolve()

    try:
        inside_proc = _run_git(
            root,
            ["rev-parse", "--is-inside-work-tree"],
            text=True,
            runner=subprocess_runner,
        )
    except (FileNotFoundError, OSError, subprocess.SubprocessError) as exc:
        fingerprint, _ = _compute_source_tree_fingerprint(root, (), {})
        return {
            "git_available": False,
            "commit_sha": None,
            "branch": None,
            "dirty": None,
            "relevant_dirty": None,
            "reproducible_from_commit_only": False,
            "reproducibility_note": "Git repository/executable unavailable; see source_tree_sha256.",
            "dirty_tracked_files": [],
            "untracked_relevant_files": [],
            "patch_sha256": None,
            "source_tree_sha256": fingerprint,
            "error": f"{type(exc).__name__}: {exc}",
        }

    if inside_proc.returncode != 0 or inside_proc.stdout.strip().lower() != "true":
        fingerprint, _ = _compute_source_tree_fingerprint(root, (), {})
        return {
            "git_available": False,
            "commit_sha": None,
            "branch": None,
            "dirty": None,
            "relevant_dirty": None,
            "reproducible_from_commit_only": False,
            "reproducibility_note": "Directory is not a Git work tree; see source_tree_sha256.",
            "dirty_tracked_files": [],
            "untracked_relevant_files": [],
            "patch_sha256": None,
            "source_tree_sha256": fingerprint,
            "error": (inside_proc.stderr or "Not inside a Git work tree").strip(),
        }

    commit_proc = _run_git(root, ["rev-parse", "HEAD"], text=True, runner=subprocess_runner)
    branch_proc = _run_git(root, ["rev-parse", "--abbrev-ref", "HEAD"], text=True, runner=subprocess_runner)
    status_proc = _run_git(
        root,
        ["status", "--porcelain=v1", "-z", "--untracked-files=all"],
        text=True,
        runner=subprocess_runner,
    )
    ls_proc = _run_git(root, ["ls-files", "-z"], text=True, runner=subprocess_runner)
    diff_proc = _run_git(
        root,
        ["diff", "--binary", "HEAD", "--", *RELEVANT_SOURCE_ROOTS],
        text=False,
        runner=subprocess_runner,
    )

    commit_sha = commit_proc.stdout.strip() if commit_proc.returncode == 0 else None
    branch = branch_proc.stdout.strip() if branch_proc.returncode == 0 else None

    all_records = _parse_porcelain_z_records(status_proc.stdout if status_proc.returncode == 0 else "")
    dirty_overall = len(all_records) > 0

    status_map: dict[str, str] = {}
    dirty_tracked: list[dict[str, Any]] = []
    untracked_relevant: list[dict[str, Any]] = []

    for xy, rel_path in sorted(all_records, key=lambda item: item[1]):
        if not is_relevant_source_path(rel_path):
            continue
        status_map[rel_path] = xy
        file_record = _inspect_source_file(root, rel_path, xy)
        if xy == "??":
            untracked_relevant.append(file_record)
        else:
            dirty_tracked.append(file_record)

    tracked_files = _decode_z_tokens(ls_proc.stdout if ls_proc.returncode == 0 else "")
    source_tree_sha256, _ = _compute_source_tree_fingerprint(root, tracked_files, status_map)

    diff_bytes = diff_proc.stdout if diff_proc.returncode == 0 and isinstance(diff_proc.stdout, (bytes, bytearray)) else b""
    patch_sha256 = hashlib.sha256(diff_bytes).hexdigest() if diff_bytes else None

    relevant_dirty = bool(dirty_tracked or untracked_relevant or patch_sha256)
    reproducible_from_commit_only = (commit_sha is not None) and (not dirty_overall)

    note = (
        "Clean Git working tree matching HEAD commit."
        if reproducible_from_commit_only
        else (
            "Working tree contains uncommitted modifications or untracked files; "
            "not reproducible from commit_sha alone (see dirty_tracked_files, "
            "untracked_relevant_files, patch_sha256, and source_tree_sha256)."
        )
    )

    return {
        "git_available": True,
        "commit_sha": commit_sha,
        "branch": branch,
        "dirty": dirty_overall,
        "relevant_dirty": relevant_dirty,
        "reproducible_from_commit_only": reproducible_from_commit_only,
        "reproducibility_note": note,
        "dirty_tracked_files": dirty_tracked,
        "untracked_relevant_files": untracked_relevant,
        "patch_sha256": patch_sha256,
        "source_tree_sha256": source_tree_sha256,
        "error": None,
    }


# ---------------------------------------------------------------------------
# Environment Collector
# ---------------------------------------------------------------------------


def _read_pyproject_version(repo_root: Path | None) -> str:
    if repo_root is None:
        return "unavailable"
    pyproject_path = repo_root / "pyproject.toml"
    if not pyproject_path.is_file():
        return "unavailable"
    try:
        data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
        project = data.get("project", {})
        version = project.get("version")
        return str(version) if version else "unavailable"
    except Exception:
        return "unavailable"


def collect_environment_provenance(
    *,
    repo_root: Path | str | None = None,
    timestamp_utc: str | None = None,
    version_lookup: Callable[[str], str] = importlib.metadata.version,
    python_version: str | None = None,
    os_platform: str | None = None,
    architecture: str | None = None,
) -> dict[str, Any]:
    """Capture project, Python runtime, OS/architecture, and dependency versions cleanly."""
    resolved_root = Path(repo_root).resolve() if repo_root is not None else None

    try:
        project_version = str(version_lookup("dconn"))
    except Exception:
        project_version = _read_pyproject_version(resolved_root)

    dependencies: dict[str, str] = {}
    for pkg in TRACKED_DEPENDENCY_PACKAGES:
        try:
            dependencies[pkg] = str(version_lookup(pkg))
        except Exception:
            dependencies[pkg] = "unavailable"

    captured_at = (
        timestamp_utc
        if timestamp_utc is not None
        else datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    )

    return {
        "captured_at_utc": captured_at,
        "project_version": project_version,
        "python_version": python_version if python_version is not None else platform.python_version(),
        "os_platform": os_platform if os_platform is not None else platform.platform(),
        "architecture": architecture if architecture is not None else platform.machine(),
        "dependencies": dependencies,
    }


# ---------------------------------------------------------------------------
# Artifact Inspectors (SHA-256, CSV, PNG)
# ---------------------------------------------------------------------------


def inspect_csv_artifact(
    path: Path | str,
    *,
    root: Path | str | None = None,
) -> dict[str, Any]:
    """Inspect a CSV artifact cleanly without mutating or normalizing its contents."""
    target = Path(path)
    digest_info = inspect_file_digest(target, root=root)
    base: dict[str, Any] = {
        "path": digest_info["path"],
        "file_type": "csv",
        "exists": digest_info["exists"],
        "readable": digest_info["readable"],
        "valid": False,
        "sha256": digest_info["sha256"],
        "size_bytes": digest_info["size_bytes"],
        "row_count": None,
        "columns": [],
        "error": digest_info["error"],
    }
    if not digest_info["readable"]:
        return base

    try:
        with target.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle)
            header = next(reader, None)
            if header is None:
                base["error"] = "CSV file is empty (missing header row)"
                return base
            row_count = sum(1 for _ in reader)
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        base["error"] = f"{type(exc).__name__}: {exc}"
        return base

    base["valid"] = True
    base["row_count"] = row_count
    base["columns"] = list(header)
    base["error"] = None
    return base


def inspect_png_artifact(
    path: Path | str,
    *,
    root: Path | str | None = None,
) -> dict[str, Any]:
    """Validate a PNG via signature, IHDR/IEND chunk walk, CRC-32, and optional pHYs DPI."""
    target = Path(path)
    digest_info = inspect_file_digest(target, root=root)
    base: dict[str, Any] = {
        "path": digest_info["path"],
        "file_type": "png",
        "exists": digest_info["exists"],
        "readable": digest_info["readable"],
        "valid": False,
        "sha256": digest_info["sha256"],
        "size_bytes": digest_info["size_bytes"],
        "width": None,
        "height": None,
        "dpi": None,
        "error": digest_info["error"],
    }
    if not digest_info["readable"]:
        return base

    try:
        with target.open("rb") as handle:
            sig = handle.read(8)
            if sig != _PNG_SIGNATURE:
                base["error"] = "Invalid PNG signature"
                return base

            width: int | None = None
            height: int | None = None
            dpi: list[float] | None = None
            saw_iend = False
            chunk_index = 0

            while True:
                header = handle.read(8)
                if not header:
                    break
                if len(header) != 8:
                    base["error"] = "Truncated PNG chunk header"
                    return base

                length, ctype = struct.unpack(">I4s", header)
                data = handle.read(length)
                if len(data) != length:
                    base["error"] = f"Truncated PNG chunk data in {ctype.decode('latin1', errors='replace')}"
                    return base

                crc_bytes = handle.read(4)
                if len(crc_bytes) != 4:
                    base["error"] = f"Truncated PNG CRC in {ctype.decode('latin1', errors='replace')}"
                    return base

                (expected_crc,) = struct.unpack(">I", crc_bytes)
                actual_crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
                if actual_crc != expected_crc:
                    base["error"] = f"Corrupt PNG CRC in {ctype.decode('latin1', errors='replace')}"
                    return base

                if chunk_index == 0:
                    if ctype != b"IHDR" or length != 13:
                        base["error"] = "PNG first chunk must be 13-byte IHDR"
                        return base
                    width, height = struct.unpack(">II", data[:8])
                    if width <= 0 or height <= 0:
                        base["error"] = "PNG IHDR dimensions must be positive"
                        return base
                elif ctype == b"pHYs" and length == 9:
                    px_per_unit, py_per_unit, unit = struct.unpack(">IIB", data)
                    if unit == 1 and px_per_unit > 0 and py_per_unit > 0:
                        dpi = [round(px_per_unit * 0.0254, 4), round(py_per_unit * 0.0254, 4)]
                elif ctype == b"IEND":
                    if length != 0:
                        base["error"] = "PNG IEND chunk must be empty"
                        return base
                    saw_iend = True
                    if handle.read(1):
                        base["error"] = "Trailing bytes after PNG IEND chunk"
                        return base
                    break

                chunk_index += 1

            if width is None or height is None or not saw_iend:
                base["error"] = "Truncated PNG (missing IHDR or IEND)"
                return base
    except OSError as exc:
        base["error"] = f"{type(exc).__name__}: {exc}"
        return base

    base["valid"] = True
    base["width"] = width
    base["height"] = height
    base["dpi"] = dpi
    base["error"] = None
    return base


def inspect_artifact(path: Path | str, *, root: Path | str | None = None) -> dict[str, Any]:
    """Dispatch inspection based on file suffix (``.csv``, ``.png``, or generic file)."""
    target = Path(path)
    suffix = target.suffix.lower()
    if suffix == ".csv":
        return inspect_csv_artifact(target, root=root)
    if suffix == ".png":
        return inspect_png_artifact(target, root=root)
    info = inspect_file_digest(target, root=root)
    return {
        "path": info["path"],
        "file_type": suffix.lstrip(".") or "binary",
        "exists": info["exists"],
        "readable": info["readable"],
        "valid": bool(info["readable"]),
        "sha256": info["sha256"],
        "size_bytes": info["size_bytes"],
        "error": info["error"],
    }


# ---------------------------------------------------------------------------
# Canonical Experiment Metadata Registry
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CanonicalExperimentSpec:
    """Declarative provenance specification for one canonical DConn experiment family."""

    experiment_id: str
    title: str
    artifact_kind: Literal["dataset", "figure"]
    generating_script: str
    output_artifacts: tuple[str, ...]
    input_artifacts: tuple[str, ...] = ()
    scenarios: tuple[str, ...] = ("B0", "B1", "B2", "B3")
    explicit_parameters: dict[str, Any] = field(default_factory=dict)
    implicit_defaults: dict[str, Any] = field(default_factory=dict)
    module_defaults_comparison: dict[str, Any] = field(default_factory=dict)
    api_defaults_comparison: dict[str, Any] = field(default_factory=dict)
    seed_formulas: dict[str, str] = field(default_factory=dict)
    simulation_assumptions: tuple[str, ...] = ()
    historical_metadata_gaps: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


CANONICAL_EXPERIMENT_REGISTRY: dict[str, CanonicalExperimentSpec] = {
    "stage1_correlation": CanonicalExperimentSpec(
        experiment_id="stage1_correlation",
        title="Stage 1 Multi-Seed Identity Correlation Study",
        artifact_kind="dataset",
        generating_script="experiments/run_correlation_study.py",
        output_artifacts=(
            "results/correlation_study_transitions.csv",
            "results/correlation_study_seed_means.csv",
            "results/correlation_study_summary.csv",
        ),
        input_artifacts=(),
        scenarios=("B0", "B1", "B2", "B3"),
        explicit_parameters={
            "seeds": [11, 22, 33, 44, 55],
            "node_counts": [10, 50, 100],
            "timing_jitters": [0.0, 0.2],
            "epochs": [0, 1, 2, 3, 4],
            "ttl": 10,
            "transmission_delay": 1.0,
            "approximate_timing_tolerance": 0.45,
            "attacks": ["direct", "exact_traffic", "approximate_traffic"],
            "timing_seed_override": "1000 + seed",
            "output_dir": "results",
        },
        implicit_defaults={
            "extra_edge_probability": 0.15,
            "source": 0,
            "message_id_template": "dconn-message-epoch-{epoch}",
            "num_messages_per_epoch": 1,
            "groupby_sort": True,
            "std_na_fill": 0.0,
        },
        module_defaults_comparison={
            "run_multi_epoch_suite.timing_seed": 42,
            "runner_override": "1000 + seed",
            "reason": "Direct module callers without timing_seed get 42 rather than runner 1000 + seed.",
        },
        api_defaults_comparison={
            "IdentityInvestigationCreateRequest.node_count": 16,
            "IdentityInvestigationCreateRequest.seed": 11,
            "IdentityInvestigationCreateRequest.scenario": "B1",
            "store_timing_seed_formula": "1000 + req.seed",
        },
        seed_formulas={
            "topology_seed": "seed",
            "secrets_seed": "seed (sha256('DConn-simulation:{seed}:{node}'))",
            "timing_seed": "1000 + seed",
            "epoch_timing_seed": "(1000 + seed) + epoch",
            "workload_seed": "not_applicable (deterministic source=0)",
        },
        simulation_assumptions=(
            "Static topology per (node_count, seed) across epochs.",
            "Single message per epoch injected at source=0.",
            "Sender-only forwarding logs yield zero intra-node inter-transmission intervals.",
            "Abstract SimPy/NetworkX model without BLE MAC/RPA addresses or RF contention.",
        ),
        historical_metadata_gaps=(
            "Execution timestamp and original host environment are not stored inside canonical CSVs.",
        ),
    ),
    "stage1_graph_reconstruction": CanonicalExperimentSpec(
        experiment_id="stage1_graph_reconstruction",
        title="Stage 1 Announcement-Only Graph Reconstruction Study",
        artifact_kind="dataset",
        generating_script="experiments/run_graph_reconstruction_study.py",
        output_artifacts=(
            "results/graph_reconstruction_study_runs.csv",
            "results/graph_reconstruction_study_summary.csv",
        ),
        input_artifacts=(),
        scenarios=("B0", "B1", "B2", "B3"),
        explicit_parameters={
            "seeds": [11, 22, 33, 44, 55],
            "node_counts": [10, 50, 100],
            "epoch": 1,
            "ttl": 10,
            "transmission_delay": 1.0,
            "attack": "announcement_only",
            "evaluation_target": "physical_graph_edges",
            "output_dir": "results",
        },
        implicit_defaults={
            "extra_edge_probability": 0.15,
            "timing_jitter": 0.0,
            "timing_seed": 42,
            "source": 0,
            "message_id": "dconn-experiment-message",
            "std_na_fill": 0.0,
        },
        module_defaults_comparison={
            "run_experiment_suite.seed": 42,
            "run_experiment_suite.node_counts": [10, 50, 100],
        },
        api_defaults_comparison={
            "ComparisonCreateRequest.node_count": 16,
            "ComparisonCreateRequest.seed": 42,
            "SimulationCreateRequest.node_count": 18,
            "SimulationCreateRequest.seed": 11,
            "jitter_gt_0_message_id_differs": "dconn-live-{scenario}-e{epoch} vs dconn-experiment-message",
        },
        seed_formulas={
            "topology_seed": "seed",
            "secrets_seed": "seed (sha256('DConn-simulation:{seed}:{node}'))",
            "timing_seed": "42 (default, unused at timing_jitter=0.0)",
            "workload_seed": "not_applicable (deterministic source=0)",
        },
        simulation_assumptions=(
            "Explicit 1-hop neighbour disclosure in B0/B1; token-only announcements in B2/B3.",
            "Static undirected connected mesh with extra_edge_probability=0.15.",
        ),
        historical_metadata_gaps=(
            "Execution timestamp and original host environment are not stored inside canonical CSVs.",
        ),
    ),
    "stage1_figures": CanonicalExperimentSpec(
        experiment_id="stage1_figures",
        title="Stage 1 Canonical Research Visualization Figures",
        artifact_kind="figure",
        generating_script="experiments/generate_visualizations.py",
        output_artifacts=(
            "results/figures/direct_jitter_0.png",
            "results/figures/exact_traffic_jitter_0.png",
            "results/figures/exact_traffic_jitter_0_2.png",
            "results/figures/approximate_traffic_jitter_0.png",
            "results/figures/approximate_traffic_jitter_0_2.png",
            "results/figures/graph_f1.png",
            "results/figures/graph_jaccard.png",
        ),
        input_artifacts=(
            "results/correlation_study_summary.csv",
            "results/graph_reconstruction_study_summary.csv",
        ),
        scenarios=("B0", "B1", "B2", "B3"),
        explicit_parameters={
            "dpi": 300,
            "figsize": [10, 6],
            "bbox_inches": "tight",
            "scenario_order": ["B0", "B1", "B2", "B3"],
            "node_order": [10, 50, 100],
            "direct_jitters_plotted": [0.0],
            "traffic_jitters_plotted": [0.0, 0.2],
            "identical_series_collapsed_via": "np.allclose",
            "output_dir": "results/figures",
        },
        implicit_defaults={
            "matplotlib_default_color_cycle": True,
            "plt_tight_layout": True,
        },
        module_defaults_comparison={},
        api_defaults_comparison={},
        seed_formulas={"randomness": "none (deterministic aggregation plots from summary CSVs)"},
        simulation_assumptions=(
            "Plots mean +/- 1 std across 5 seeds from precomputed Stage 1 summary CSVs.",
        ),
        historical_metadata_gaps=(
            "Exact generation timestamp and host fontconfig details are unrecorded beyond PNG Software chunk.",
        ),
    ),
    "stage4_workload_correlation": CanonicalExperimentSpec(
        experiment_id="stage4_workload_correlation",
        title="Stage 4 Multi-Message Workload Identity Correlation Study",
        artifact_kind="dataset",
        generating_script="experiments/run_stage4_workload_correlation.py",
        output_artifacts=(
            "results/stage4/workload_correlation_transitions.csv",
            "results/stage4/workload_correlation_seed_means.csv",
            "results/stage4/workload_correlation_summary.csv",
        ),
        input_artifacts=(),
        scenarios=("B0", "B1", "B2", "B3"),
        explicit_parameters={
            "seeds": [11, 22, 33, 44, 55],
            "node_counts": [10, 50, 100],
            "epochs": [0, 1, 2, 3, 4],
            "num_messages": 6,
            "ttl": 10,
            "transmission_delay": 1.0,
            "timing_jitters": [0.0, 0.2],
            "injection_jitter_rule": "equals timing_jitter",
            "regimes": {
                "stationary": {
                    "stationary_schedule": True,
                    "tolerances": [0.05, 0.25, 0.45],
                },
                "varying_sources": {
                    "stationary_schedule": False,
                    "tolerances": [0.45],
                },
            },
            "attacks": [
                "direct",
                "exact_traffic",
                "exact_message_aware",
                "approximate_traffic",
                "approximate_message_aware",
            ],
            "timing_seed_override": "1000 + seed",
            "workload_seed_override": "2000 + seed",
            "output_dir": "results/stage4",
        },
        implicit_defaults={
            "extra_edge_probability": 0.15,
            "guard": 1.0,
            "slot_stride": None,
            "slot_stride_formula": "ttl * (delay + timing_jitter) + 2 * injection_jitter + guard",
            "std_na_fill": 0.0,
        },
        module_defaults_comparison={
            "run_workload_multi_epoch_suite.timing_seed": 1000,
            "run_workload_multi_epoch_suite.workload_seed": 2000,
            "runner_override": "1000 + seed and 2000 + seed (not constant defaults)",
        },
        api_defaults_comparison={
            "CustomStudyCreateRequest": "Uses single-message run_multi_epoch_suite (not Stage 4 multi-message workload)",
        },
        seed_formulas={
            "topology_seed": "seed",
            "secrets_seed": "seed",
            "timing_seed": "1000 + seed",
            "epoch_timing_seed": "(1000 + seed) + epoch",
            "epoch_injection_seed": "(1000 + seed) + epoch",
            "workload_seed": "2000 + seed",
            "effective_source_seed": "2000 + seed (stationary) OR (2000 + seed) + epoch (varying_sources)",
        },
        simulation_assumptions=(
            "Staggered non-overlapping flood slots isolate consecutive messages.",
            "Observable cleartext message_id assumed for message-aware signature grouping.",
            "varying_sources varies source selection only while holding num_messages=6 and ttl=10 fixed.",
        ),
        historical_metadata_gaps=(
            "Run timestamp, wall-clock duration, and dirty Git source hash at generation time were not persisted on disk.",
        ),
    ),
    "stage4_ttl_inference": CanonicalExperimentSpec(
        experiment_id="stage4_ttl_inference",
        title="Stage 4 TTL-Causality vs Announcement-Only Topology Inference Study",
        artifact_kind="dataset",
        generating_script="experiments/run_stage4_ttl_inference.py",
        output_artifacts=(
            "results/stage4/ttl_inference_runs.csv",
            "results/stage4/ttl_inference_seed_means.csv",
            "results/stage4/ttl_inference_summary.csv",
        ),
        input_artifacts=(),
        scenarios=("B0", "B1", "B2", "B3"),
        explicit_parameters={
            "seeds": [11, 22, 33, 44, 55],
            "node_counts": [10, 50, 100],
            "epoch": 1,
            "ttl": 10,
            "transmission_delay": 1.0,
            "extra_edge_probability": 0.15,
            "num_messages_list": [1, 6],
            "timing_jitters": [0.0, 0.2],
            "inference_modes": ["unique_candidate_only", "ambiguity_bounded", "all_candidates"],
            "max_parent_candidates": 2,
            "delay_padding": 0.0,
            "evaluation_targets": ["first_arrival_forwarding_edges", "physical_graph_edges"],
            "announcement_only_deduplication": "recorded once per (scenario, node_count, seed) with num_messages=None, timing_jitter=None",
            "timing_seed_override": "1000 + seed",
            "workload_seed_override": "2000 + seed",
            "output_dir": "results/stage4",
        },
        implicit_defaults={
            "stationary_schedule": True,
            "injection_jitter_rule": "equals timing_jitter",
            "guard": 1.0,
            "slot_stride": None,
            "min_delay_formula": "max(0.0, transmission_delay - timing_jitter - delay_padding)",
            "max_delay_formula": "transmission_delay + timing_jitter + delay_padding",
            "std_na_fill": 0.0,
        },
        module_defaults_comparison={
            "run_ttl_graph_inference_comparison.timing_seed": 1000,
            "run_ttl_graph_inference_comparison.workload_seed": 2000,
            "runner_override": "1000 + seed and 2000 + seed",
        },
        api_defaults_comparison={
            "TTLInferenceCreateRequest.timing_seed": 1000,
            "TTLInferenceCreateRequest.workload_seed": 2000,
            "divergence_note": "API defaults static 1000/2000 regardless of seed; Stage 4 script uses 1000+seed/2000+seed.",
        },
        seed_formulas={
            "topology_seed": "seed",
            "secrets_seed": "seed",
            "timing_seed": "1000 + seed",
            "epoch_timing_seed": "(1000 + seed) + epoch",
            "epoch_injection_seed": "(1000 + seed) + epoch",
            "workload_seed": "2000 + seed",
        },
        simulation_assumptions=(
            "Target 1 (first_arrival_forwarding_edges) and Target 2 (physical_graph_edges) scored strictly separately.",
            "Candidate edges indicate causal plausibility within [min_delay, max_delay], not confirmed physical adjacency.",
            "Cleartext (sender, message_id, ttl, time) assumed observable on observer_events.",
        ),
        historical_metadata_gaps=(
            "Run timestamp, wall-clock duration, and dirty Git source hash at generation time were not persisted on disk.",
        ),
    ),
    "stage4_figures": CanonicalExperimentSpec(
        experiment_id="stage4_figures",
        title="Stage 4 Evaluation Visualization Figures",
        artifact_kind="figure",
        generating_script="experiments/generate_stage4_visualizations.py",
        output_artifacts=(
            "results/stage4/figures/attack_overview_b0_to_b3.png",
            "results/stage4/figures/workload_correlation_by_size.png",
            "results/stage4/figures/workload_tolerance_sensitivity.png",
            "results/stage4/figures/ttl_inference_targets_comparison.png",
            "results/stage4/figures/ttl_ambiguity_diagnostics.png",
        ),
        input_artifacts=(
            "results/stage4/workload_correlation_summary.csv",
            "results/stage4/ttl_inference_summary.csv",
        ),
        scenarios=("B0", "B1", "B2", "B3"),
        explicit_parameters={
            "dpi": 300,
            "bbox_inches": "tight",
            "scenarios": ["B0", "B1", "B2", "B3"],
            "node_counts": [10, 50, 100],
            "figure_slices": {
                "attack_overview_b0_to_b3.png": {"node_count": 50, "num_messages": 6, "timing_jitter": 0.2, "timing_tolerance": 0.45},
                "workload_correlation_by_size.png": {"scenario": "B3", "regimes": ["stationary", "varying_sources"]},
                "workload_tolerance_sensitivity.png": {"scenario": "B3", "regime": "stationary", "attack": "approximate_message_aware"},
                "ttl_inference_targets_comparison.png": {"scenario": "B3", "num_messages": 6, "targets": ["first_arrival_forwarding_edges", "physical_graph_edges"]},
                "ttl_ambiguity_diagnostics.png": {"scenario": "B3", "num_messages": [1, 6], "jitters": [0.0, 0.2]},
            },
            "output_dir": "results/stage4/figures",
        },
        implicit_defaults={
            "matplotlib_default_color_cycle": True,
            "plt_tight_layout": True,
        },
        module_defaults_comparison={},
        api_defaults_comparison={},
        seed_formulas={"randomness": "none (deterministic aggregation plots from Stage 4 summary CSVs)"},
        simulation_assumptions=(
            "Plots selected Stage 4 research slices from precomputed summary CSVs.",
        ),
        historical_metadata_gaps=(
            "Exact generation timestamp and host fontconfig details are unrecorded beyond PNG Software chunk.",
        ),
    ),
}


def get_experiment_spec(experiment_id: str) -> CanonicalExperimentSpec:
    """Return a canonical experiment specification or raise KeyError if unknown."""
    if experiment_id not in CANONICAL_EXPERIMENT_REGISTRY:
        raise KeyError(f"Unknown canonical experiment_id: {experiment_id}")
    return CANONICAL_EXPERIMENT_REGISTRY[experiment_id]


def list_experiment_specs() -> list[CanonicalExperimentSpec]:
    """Return canonical experiment specs in deterministic insertion/ID order."""
    return list(CANONICAL_EXPERIMENT_REGISTRY.values())


# ---------------------------------------------------------------------------
# Deterministic Canonical JSON Serialization
# ---------------------------------------------------------------------------

_FORBIDDEN_SELF_HASH_KEYS: frozenset[str] = frozenset({"self_sha256", "manifest_sha256", "index_sha256"})
RETROSPECTIVE_GENERATION_MODE = "captured_from_existing_artifacts"
GENERATED_JSON_FILE_MODE = 0o644
REQUIRED_MANIFEST_FIELDS: tuple[str, ...] = (
    "schema_version",
    "experiment_id",
    "title",
    "generated_at_utc",
    "generating_script",
    "generation_mode",
    "reproducible_from_commit_only",
    "git",
    "environment",
    "configuration",
    "input_artifacts",
    "artifacts",
    "historical_metadata_gaps",
    "limitations",
)
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def normalize_canonical_json_value(
    value: Any,
    *,
    non_finite: Literal["reject", "null"] = "reject",
    reject_self_hash: bool = True,
) -> Any:
    """Recursively validate/normalize values for canonical deterministic RFC 8259 JSON."""
    if value is None or isinstance(value, (bool, str, int)):
        return value
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            if non_finite == "reject":
                raise ValueError(f"Non-finite float not permitted in canonical JSON: {value!r}")
            return None
        return value
    if isinstance(value, Path):
        return PurePosixPath(value.as_posix()).as_posix()
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for k in sorted(value.keys(), key=lambda item: str(item)):
            key_str = str(k)
            if reject_self_hash and key_str in _FORBIDDEN_SELF_HASH_KEYS:
                raise ValueError(f"Self-referential hash field '{key_str}' is forbidden in manifest JSON")
            out[key_str] = normalize_canonical_json_value(
                value[k],
                non_finite=non_finite,
                reject_self_hash=reject_self_hash,
            )
        return out
    if isinstance(value, (list, tuple)):
        return [
            normalize_canonical_json_value(
                item,
                non_finite=non_finite,
                reject_self_hash=reject_self_hash,
            )
            for item in value
        ]
    if hasattr(value, "to_dict") and callable(value.to_dict):
        return normalize_canonical_json_value(
            value.to_dict(),
            non_finite=non_finite,
            reject_self_hash=reject_self_hash,
        )
    raise TypeError(f"Unsupported type for canonical JSON serialization: {type(value).__name__}")


def dumps_canonical_json(
    payload: Any,
    *,
    non_finite: Literal["reject", "null"] = "reject",
    reject_self_hash: bool = True,
    indent: int = 2,
) -> str:
    """Serialize payload into deterministic sorted-key UTF-8 RFC 8259 JSON with trailing newline."""
    normalized = normalize_canonical_json_value(
        payload,
        non_finite=non_finite,
        reject_self_hash=reject_self_hash,
    )
    return (
        json.dumps(
            normalized,
            sort_keys=True,
            indent=indent,
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n"
    )


# ---------------------------------------------------------------------------
# Path Safety, Retrospective Manifest Building, Atomic Persistence, Validation
# ---------------------------------------------------------------------------


def ensure_safe_provenance_dir(repo_root: Path | str, output_dir: Path | str) -> Path:
    """Ensure manifest writes cannot target canonical results/ or source directories."""
    root = Path(repo_root).resolve()
    raw_out = Path(output_dir)
    target = (root / raw_out).resolve() if not raw_out.is_absolute() else raw_out.resolve()

    if target == root:
        raise ValueError(f"Refusing to write provenance manifests into repository root: {target}")

    for protected in ("src", "experiments", "dashboard", "frontend", "docs", "tests"):
        prot_path = (root / protected).resolve()
        if target == prot_path or prot_path in target.parents:
            raise ValueError(f"Refusing to write provenance manifests inside protected path: {target}")

    results_dir = (root / "results").resolve()
    allowed_prov_dir = (results_dir / "provenance").resolve()
    if target == results_dir or (results_dir in target.parents and target != allowed_prov_dir and allowed_prov_dir not in target.parents):
        raise ValueError(
            f"Refusing to write provenance files inside '{target}'; only 'results/provenance/' is permitted under results/"
        )

    return target


def _strict_loads_canonical_json(raw_text: str) -> Any:
    def _reject_constant(token: str) -> Any:
        raise ValueError(f"Non-finite JSON constant not permitted: {token}")

    return json.loads(raw_text, parse_constant=_reject_constant)


def _contains_forbidden_self_hash(value: Any) -> str | None:
    if isinstance(value, dict):
        for k, v in value.items():
            if str(k) in _FORBIDDEN_SELF_HASH_KEYS:
                return str(k)
            found = _contains_forbidden_self_hash(v)
            if found is not None:
                return found
    elif isinstance(value, list):
        for item in value:
            found = _contains_forbidden_self_hash(item)
            if found is not None:
                return found
    return None


def build_experiment_manifest(
    experiment_id: str,
    *,
    repo_root: Path | str,
    timestamp_utc: str | None = None,
    git_info: dict[str, Any] | None = None,
    env_info: dict[str, Any] | None = None,
    strict: bool = True,
) -> dict[str, Any]:
    """Build a retrospective provenance manifest for one canonical experiment family."""
    spec = get_experiment_spec(experiment_id)
    root = Path(repo_root).resolve()
    captured_at = (
        timestamp_utc
        if timestamp_utc is not None
        else datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    )
    resolved_git = (
        dict(git_info)
        if git_info is not None
        else collect_git_provenance(root)
    )
    resolved_env = (
        dict(env_info)
        if env_info is not None
        else collect_environment_provenance(repo_root=root, timestamp_utc=captured_at)
    )

    input_records = [inspect_artifact(root / rel_path, root=root) for rel_path in spec.input_artifacts]
    output_records = [inspect_artifact(root / rel_path, root=root) for rel_path in spec.output_artifacts]

    if strict:
        for rec in [*input_records, *output_records]:
            if not rec.get("exists"):
                raise FileNotFoundError(
                    f"Required canonical artifact missing for '{experiment_id}': {rec.get('path')}"
                )
            if not rec.get("valid"):
                raise ValueError(
                    f"Canonical artifact invalid for '{experiment_id}': {rec.get('path')} ({rec.get('error')})"
                )

    limitations: list[str] = [
        "Retrospective capture: manifests describe existing artifacts inspected after generation rather than live original execution hooks.",
        "Filesystem modification times (st_mtime) are not used or claimed as historical experiment execution timestamps.",
    ]
    if not resolved_git.get("reproducible_from_commit_only"):
        limitations.append(
            "Current Git working tree is dirty or Git is unavailable; commit_sha alone does not establish reproduction (see source_tree_sha256)."
        )
    if spec.artifact_kind == "figure":
        limitations.append(
            "Matplotlib PNG binary hashes depend on Matplotlib/FreeType/fontconfig versions and environment settings; verify plotted summary CSV hashes alongside figure dimensions."
        )

    historical_gaps = list(spec.historical_metadata_gaps)
    historical_gaps.append(
        "Original execution timestamp, original Git state, original host OS, and original dependency versions at generation time are unrecorded."
    )

    return {
        "schema_version": PROVENANCE_SCHEMA_VERSION,
        "experiment_id": spec.experiment_id,
        "title": spec.title,
        "generated_at_utc": captured_at,
        "generating_script": spec.generating_script,
        "generation_mode": RETROSPECTIVE_GENERATION_MODE,
        "reproducible_from_commit_only": bool(resolved_git.get("reproducible_from_commit_only")),
        "git": {
            **resolved_git,
            "capture_role": "current_capture_state",
            "historical_commit_sha": "unknown",
        },
        "environment": {
            **resolved_env,
            "capture_role": "current_capture_environment",
            "historical_execution_environment": {
                "original_execution_timestamp_utc": "not_recorded",
                "original_git_commit": "not_recorded",
                "original_host_os": "not_recorded",
                "original_python_version": "not_recorded",
                "original_dependency_versions": "not_recorded",
            },
        },
        "configuration": {
            "scenarios": list(spec.scenarios),
            "explicit_parameters": spec.explicit_parameters,
            "implicit_defaults": spec.implicit_defaults,
            "module_defaults_comparison": spec.module_defaults_comparison,
            "api_defaults_comparison": spec.api_defaults_comparison,
            "seed_formulas": spec.seed_formulas,
            "simulation_assumptions": list(spec.simulation_assumptions),
            "historical_config_verifiability": "verified_against_generating_script_source",
            "original_wall_clock_duration": "not_recorded",
        },
        "input_artifacts": input_records,
        "artifacts": output_records,
        "historical_metadata_gaps": historical_gaps,
        "limitations": limitations,
    }


def build_provenance_index(
    manifest_entries: list[tuple[str, dict[str, Any], str]],
    *,
    repo_root: Path | str,
    provenance_dir: Path | str,
    timestamp_utc: str,
    git_info: dict[str, Any],
) -> dict[str, Any]:
    """Build project-wide index referencing all six manifests (excluding self-hash)."""
    root = Path(repo_root).resolve()
    prov_dir = Path(provenance_dir).resolve()

    manifest_summaries: list[dict[str, Any]] = []
    artifact_index: list[dict[str, Any]] = []
    seen_artifacts: set[str] = set()

    for exp_id, manifest, serialized_json in manifest_entries:
        spec = get_experiment_spec(exp_id)
        raw_bytes = serialized_json.encode("utf-8")
        manifest_path_rel = to_relative_posix(prov_dir / f"{exp_id}.json", root)
        manifest_summaries.append(
            {
                "experiment_id": exp_id,
                "title": manifest["title"],
                "artifact_kind": spec.artifact_kind,
                "manifest_path": manifest_path_rel,
                "sha256": hashlib.sha256(raw_bytes).hexdigest(),
                "size_bytes": len(raw_bytes),
                "generating_script": manifest["generating_script"],
                "artifact_count": len(manifest["artifacts"]),
                "artifact_paths": [item["path"] for item in manifest["artifacts"]],
                "input_artifact_paths": [item["path"] for item in manifest["input_artifacts"]],
            }
        )
        for art in manifest["artifacts"]:
            art_path = str(art["path"])
            if art_path in seen_artifacts:
                raise ValueError(f"Duplicate output artifact in provenance index: {art_path}")
            seen_artifacts.add(art_path)
            artifact_index.append(
                {
                    "path": art_path,
                    "file_type": art["file_type"],
                    "sha256": art["sha256"],
                    "size_bytes": art["size_bytes"],
                    "experiment_id": exp_id,
                    "manifest_path": manifest_path_rel,
                    "generating_script": manifest["generating_script"],
                }
            )

    return {
        "schema_version": PROVENANCE_SCHEMA_VERSION,
        "generated_at_utc": timestamp_utc,
        "generation_mode": RETROSPECTIVE_GENERATION_MODE,
        "reproducible_from_commit_only": bool(git_info.get("reproducible_from_commit_only")),
        "git_capture_summary": {
            "commit_sha": git_info.get("commit_sha"),
            "branch": git_info.get("branch"),
            "dirty": git_info.get("dirty"),
            "source_tree_sha256": git_info.get("source_tree_sha256"),
        },
        "manifest_count": len(manifest_summaries),
        "artifact_count": len(artifact_index),
        "manifests": manifest_summaries,
        "artifact_index": artifact_index,
    }


def _atomic_write_json_bundle(
    target_dir: Path,
    file_payloads: list[tuple[Path, str]],
    *,
    replace_fn: Callable[[Path, Path], None] = os.replace,
) -> None:
    """Stage all JSON files atomically into target_dir, cleaning up temp files on error."""
    target_dir.mkdir(parents=True, exist_ok=True)
    staged_pairs: list[tuple[Path, Path]] = []
    try:
        for dest_path, json_text in file_payloads:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="\n",
                dir=target_dir,
                prefix=f".tmp_{dest_path.stem}_",
                suffix=".json",
                delete=False,
            ) as tmp_handle:
                tmp_path = Path(tmp_handle.name)
                staged_pairs.append((tmp_path, dest_path))
                tmp_handle.write(json_text)
                tmp_handle.flush()
                os.fsync(tmp_handle.fileno())
            os.chmod(tmp_path, GENERATED_JSON_FILE_MODE)

        for tmp_path, dest_path in staged_pairs:
            replace_fn(tmp_path, dest_path)
    finally:
        for tmp_path, _ in staged_pairs:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)


def _validate_single_manifest_data(
    manifest: Any,
    expected_exp_id: str,
    *,
    root: Path,
    errors: list[str],
) -> None:
    if not isinstance(manifest, dict):
        errors.append(f"{expected_exp_id}: manifest root must be a JSON object")
        return

    forbidden_key = _contains_forbidden_self_hash(manifest)
    if forbidden_key is not None:
        errors.append(f"{expected_exp_id}: contains forbidden self-referential hash key '{forbidden_key}'")

    for req_field in REQUIRED_MANIFEST_FIELDS:
        if req_field not in manifest:
            errors.append(f"{expected_exp_id}: missing required field '{req_field}'")

    if manifest.get("schema_version") != PROVENANCE_SCHEMA_VERSION:
        errors.append(f"{expected_exp_id}: invalid schema_version '{manifest.get('schema_version')}'")
    if manifest.get("experiment_id") != expected_exp_id:
        errors.append(f"{expected_exp_id}: mismatched experiment_id '{manifest.get('experiment_id')}'")
    if manifest.get("generation_mode") != RETROSPECTIVE_GENERATION_MODE:
        errors.append(f"{expected_exp_id}: invalid generation_mode '{manifest.get('generation_mode')}'")

    git_block = manifest.get("git")
    if not isinstance(git_block, dict):
        errors.append(f"{expected_exp_id}: git block must be an object")
    else:
        if git_block.get("dirty") and manifest.get("reproducible_from_commit_only") is not False:
            errors.append(f"{expected_exp_id}: dirty Git state must set reproducible_from_commit_only=false")
        if git_block.get("historical_commit_sha") not in ("unknown", "not_recorded"):
            errors.append(f"{expected_exp_id}: historical_commit_sha must explicitly be 'unknown' or 'not_recorded'")

    env_block = manifest.get("environment")
    if not isinstance(env_block, dict):
        errors.append(f"{expected_exp_id}: environment block must be an object")
    else:
        hist_env = env_block.get("historical_execution_environment")
        if not isinstance(hist_env, dict):
            errors.append(f"{expected_exp_id}: missing historical_execution_environment block")
        else:
            for k in (
                "original_execution_timestamp_utc",
                "original_git_commit",
                "original_host_os",
                "original_python_version",
                "original_dependency_versions",
            ):
                if hist_env.get(k) not in ("not_recorded", "unknown"):
                    errors.append(f"{expected_exp_id}: historical field '{k}' must be 'not_recorded' or 'unknown'")

    spec = get_experiment_spec(expected_exp_id)

    for label, expected_paths, actual_items in (
        ("input_artifacts", spec.input_artifacts, manifest.get("input_artifacts")),
        ("artifacts", spec.output_artifacts, manifest.get("artifacts")),
    ):
        if not isinstance(actual_items, list):
            errors.append(f"{expected_exp_id}: '{label}' must be a list")
            continue
        if len(actual_items) != len(expected_paths):
            errors.append(
                f"{expected_exp_id}: expected {len(expected_paths)} {label}, found {len(actual_items)}"
            )
            continue

        actual_paths = [str(item.get("path", "")) if isinstance(item, dict) else "" for item in actual_items]
        if actual_paths != list(expected_paths):
            errors.append(f"{expected_exp_id}: {label} path list mismatch ({actual_paths} vs {list(expected_paths)})")
            continue

        for item in actual_items:
            if not isinstance(item, dict):
                errors.append(f"{expected_exp_id}: {label} item must be an object")
                continue
            rel_path = str(item.get("path", ""))
            recorded_sha = str(item.get("sha256", ""))
            if not _SHA256_RE.match(recorded_sha):
                errors.append(f"{expected_exp_id}: invalid SHA-256 format for '{rel_path}'")
                continue

            live = inspect_artifact(root / rel_path, root=root)
            if not live.get("exists") or not live.get("valid"):
                errors.append(f"{expected_exp_id}: live artifact missing/invalid at '{rel_path}': {live.get('error')}")
                continue
            if live.get("sha256") != recorded_sha:
                errors.append(f"{expected_exp_id}: SHA-256 mismatch on disk for '{rel_path}'")
            if live.get("size_bytes") != item.get("size_bytes"):
                errors.append(f"{expected_exp_id}: byte size mismatch on disk for '{rel_path}'")

            if item.get("file_type") == "csv":
                if live.get("row_count") != item.get("row_count"):
                    errors.append(f"{expected_exp_id}: CSV row_count mismatch for '{rel_path}'")
                if live.get("columns") != item.get("columns"):
                    errors.append(f"{expected_exp_id}: CSV columns mismatch for '{rel_path}'")
            elif item.get("file_type") == "png":
                if live.get("width") != item.get("width") or live.get("height") != item.get("height"):
                    errors.append(f"{expected_exp_id}: PNG dimensions mismatch for '{rel_path}'")


def validate_provenance_directory(
    repo_root: Path | str,
    provenance_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Read-only validation of all six manifests, index.json, and live canonical files."""
    root = Path(repo_root).resolve()
    prov_dir = (
        (root / provenance_dir).resolve()
        if provenance_dir is not None and not Path(provenance_dir).is_absolute()
        else (Path(provenance_dir).resolve() if provenance_dir is not None else (root / "results" / "provenance").resolve())
    )

    errors: list[str] = []
    expected_ids = [spec.experiment_id for spec in list_experiment_specs()]
    parsed_manifests: dict[str, tuple[dict[str, Any], bytes]] = {}
    checked_artifacts: set[str] = set()

    if not prov_dir.is_dir():
        return {
            "valid": False,
            "provenance_dir": to_relative_posix(prov_dir, root),
            "checked_manifests": 0,
            "checked_artifacts": 0,
            "errors": [f"Provenance directory does not exist: {prov_dir}"],
        }

    for exp_id in expected_ids:
        m_path = prov_dir / f"{exp_id}.json"
        if not m_path.is_file():
            errors.append(f"Missing experiment manifest: {to_relative_posix(m_path, root)}")
            continue
        try:
            raw_bytes = m_path.read_bytes()
            parsed = _strict_loads_canonical_json(raw_bytes.decode("utf-8"))
        except Exception as exc:
            errors.append(f"Failed parsing manifest '{exp_id}.json': {type(exc).__name__}: {exc}")
            continue
        _validate_single_manifest_data(parsed, exp_id, root=root, errors=errors)
        if isinstance(parsed, dict):
            parsed_manifests[exp_id] = (parsed, raw_bytes)
            for art in parsed.get("artifacts", []):
                if isinstance(art, dict) and art.get("path"):
                    checked_artifacts.add(str(art["path"]))

    index_path = prov_dir / "index.json"
    if not index_path.is_file():
        errors.append(f"Missing provenance index: {to_relative_posix(index_path, root)}")
    else:
        try:
            index_data = _strict_loads_canonical_json(index_path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"Failed parsing 'index.json': {type(exc).__name__}: {exc}")
            index_data = None

        if not isinstance(index_data, dict):
            if index_data is not None:
                errors.append("index.json root must be a JSON object")
        else:
            forbidden_key = _contains_forbidden_self_hash(index_data)
            if forbidden_key is not None:
                errors.append(f"index.json contains forbidden self-referential hash key '{forbidden_key}'")
            if index_data.get("schema_version") != PROVENANCE_SCHEMA_VERSION:
                errors.append(f"index.json invalid schema_version '{index_data.get('schema_version')}'")
            if index_data.get("generation_mode") != RETROSPECTIVE_GENERATION_MODE:
                errors.append(f"index.json invalid generation_mode '{index_data.get('generation_mode')}'")
            if index_data.get("manifest_count") != len(expected_ids):
                errors.append(f"index.json manifest_count expected {len(expected_ids)}, got {index_data.get('manifest_count')}")

            manifests_list = index_data.get("manifests")
            if not isinstance(manifests_list, list) or len(manifests_list) != len(expected_ids):
                errors.append(f"index.json manifests list must have length {len(expected_ids)}")
            else:
                listed_ids = [str(entry.get("experiment_id", "")) if isinstance(entry, dict) else "" for entry in manifests_list]
                if listed_ids != expected_ids:
                    errors.append(f"index.json manifest IDs mismatch: {listed_ids} vs {expected_ids}")
                else:
                    for entry in manifests_list:
                        exp_id = str(entry["experiment_id"])
                        expected_rel = to_relative_posix(prov_dir / f"{exp_id}.json", root)
                        if entry.get("manifest_path") != expected_rel:
                            errors.append(f"index.json manifest_path mismatch for {exp_id}: {entry.get('manifest_path')}")
                        if exp_id in parsed_manifests:
                            _, raw_m_bytes = parsed_manifests[exp_id]
                            actual_m_sha = hashlib.sha256(raw_m_bytes).hexdigest()
                            if entry.get("sha256") != actual_m_sha:
                                errors.append(f"index.json sha256 mismatch for manifest '{exp_id}'")
                            if entry.get("size_bytes") != len(raw_m_bytes):
                                errors.append(f"index.json size_bytes mismatch for manifest '{exp_id}'")

            art_idx = index_data.get("artifact_index")
            if not isinstance(art_idx, list) or len(art_idx) != len(checked_artifacts):
                errors.append(
                    f"index.json artifact_index expected {len(checked_artifacts)} items, got {len(art_idx) if isinstance(art_idx, list) else 'non-list'}"
                )

    return {
        "valid": len(errors) == 0,
        "provenance_dir": to_relative_posix(prov_dir, root),
        "checked_manifests": len(parsed_manifests),
        "checked_artifacts": len(checked_artifacts),
        "errors": errors,
    }


def generate_provenance_manifests(
    *,
    repo_root: Path | str,
    output_dir: Path | str | None = None,
    timestamp_utc: str | None = None,
    subprocess_runner: Callable[..., subprocess.CompletedProcess[Any]] = subprocess.run,
    version_lookup: Callable[[str], str] = importlib.metadata.version,
    replace_fn: Callable[[Path, Path], None] = os.replace,
) -> dict[str, Any]:
    """Build, validate, and atomically write all six retrospective manifests plus index.json."""
    root = Path(repo_root).resolve()
    requested_out = output_dir if output_dir is not None else (root / "results" / "provenance")
    safe_out = ensure_safe_provenance_dir(root, requested_out)

    captured_at = (
        timestamp_utc
        if timestamp_utc is not None
        else datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    )
    git_info = collect_git_provenance(root, subprocess_runner=subprocess_runner)
    env_info = collect_environment_provenance(
        repo_root=root,
        timestamp_utc=captured_at,
        version_lookup=version_lookup,
    )

    manifest_entries: list[tuple[str, dict[str, Any], str]] = []
    file_payloads: list[tuple[Path, str]] = []
    mem_errors: list[str] = []

    for spec in list_experiment_specs():
        manifest = build_experiment_manifest(
            spec.experiment_id,
            repo_root=root,
            timestamp_utc=captured_at,
            git_info=git_info,
            env_info=env_info,
            strict=True,
        )
        _validate_single_manifest_data(manifest, spec.experiment_id, root=root, errors=mem_errors)
        serialized = dumps_canonical_json(manifest, non_finite="reject", reject_self_hash=True)
        manifest_entries.append((spec.experiment_id, manifest, serialized))
        file_payloads.append((safe_out / f"{spec.experiment_id}.json", serialized))

    if mem_errors:
        raise ValueError("Pre-write manifest validation failed: " + "; ".join(mem_errors))

    index_payload = build_provenance_index(
        manifest_entries,
        repo_root=root,
        provenance_dir=safe_out,
        timestamp_utc=captured_at,
        git_info=git_info,
    )
    index_serialized = dumps_canonical_json(index_payload, non_finite="reject", reject_self_hash=True)
    file_payloads.append((safe_out / "index.json", index_serialized))

    _atomic_write_json_bundle(safe_out, file_payloads, replace_fn=replace_fn)

    validation = validate_provenance_directory(root, safe_out)
    if not validation["valid"]:
        raise ValueError("Post-write provenance validation failed: " + "; ".join(validation["errors"]))

    return {
        "provenance_dir": to_relative_posix(safe_out, root),
        "generated_at_utc": captured_at,
        "manifest_count": len(manifest_entries),
        "artifact_count": index_payload["artifact_count"],
        "validation": validation,
    }


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for retrospective manifest generation and check-only validation."""
    parser = argparse.ArgumentParser(
        description="DConn retrospective provenance manifest generator and read-only validator.",
    )
    mode_group = parser.add_mutually_exclusive_group(required=True)
    mode_group.add_argument(
        "--generate",
        action="store_true",
        help="Inspect existing canonical artifacts and atomically write manifests + index.json.",
    )
    mode_group.add_argument(
        "--check",
        action="store_true",
        help="Read-only check verifying manifests, index.json, and live canonical SHA-256 hashes.",
    )
    parser.add_argument(
        "--root",
        default=".",
        help="Repository root directory (default: current working directory).",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Target provenance directory (default: <root>/results/provenance).",
    )
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    try:
        if args.generate:
            result = generate_provenance_manifests(repo_root=root, output_dir=args.output_dir)
            sys.stdout.write(dumps_canonical_json(result))
            return 0
        validation = validate_provenance_directory(repo_root=root, provenance_dir=args.output_dir)
        sys.stdout.write(dumps_canonical_json(validation))
        return 0 if validation["valid"] else 1
    except Exception as exc:
        sys.stderr.write(f"Provenance error ({type(exc).__name__}): {exc}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
