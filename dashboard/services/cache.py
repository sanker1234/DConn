"""Streamlit-cached wrappers around data loading and live dconn simulations."""

from __future__ import annotations

import streamlit as st

from dashboard.services.data_loader import (
    DatasetBundle,
    ResearchMetadata,
    compute_research_metadata,
    load_all_datasets,
)
from dashboard.services.simulation_service import (
    LiveGraphSnapshot,
    LiveSimulationComparison,
    run_live_graph_snapshot,
    run_live_scenario_comparison,
    run_timing_tolerance_sweep,
)


@st.cache_data(ttl="15m", max_entries=4, show_spinner="Loading research datasets...")
def get_cached_bundle() -> DatasetBundle:
    """Load and cache all canonical DConn CSVs and figure metadata."""
    return load_all_datasets()


@st.cache_data(ttl="15m", max_entries=4, show_spinner=False)
def get_cached_metadata() -> ResearchMetadata:
    """Compute and cache dynamic experiment inventory from loaded datasets."""
    return compute_research_metadata(get_cached_bundle())


@st.cache_data(ttl="15m", max_entries=32, show_spinner="Running mesh topology simulation...")
def get_cached_graph_snapshot(
    scenario: str,
    node_count: int,
    seed: int,
    epoch: int,
    ttl: int,
    transmission_delay: float,
    timing_jitter: float,
    extra_edge_probability: float,
) -> LiveGraphSnapshot:
    """Cache live graph simulation snapshots by exact simulation parameters."""
    return run_live_graph_snapshot(
        scenario=scenario,
        node_count=node_count,
        seed=seed,
        epoch=epoch,
        ttl=ttl,
        transmission_delay=transmission_delay,
        timing_jitter=timing_jitter,
        extra_edge_probability=extra_edge_probability,
    )


@st.cache_data(ttl="15m", max_entries=16, show_spinner="Comparing B0-B3 in live simulation...")
def get_cached_scenario_comparison(
    node_count: int,
    seed: int,
    epoch: int,
    ttl: int,
    transmission_delay: float,
    timing_jitter: float,
) -> LiveSimulationComparison:
    """Cache live B0-B3 comparison runs."""
    return run_live_scenario_comparison(
        node_count=node_count,
        seed=seed,
        epoch=epoch,
        ttl=ttl,
        transmission_delay=transmission_delay,
        timing_jitter=timing_jitter,
    )


@st.cache_data(ttl="15m", max_entries=16, show_spinner="Running timing tolerance sweep...")
def get_cached_tolerance_sweep(
    node_count: int,
    seed: int,
    timing_jitter: float,
    tolerances: tuple[float, ...],
):
    """Cache live timing tolerance sweeps through dconn.experiments."""
    return run_timing_tolerance_sweep(
        node_count=node_count,
        seed=seed,
        timing_jitter=timing_jitter,
        tolerances=tolerances,
    )
