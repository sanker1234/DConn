"""F. Research Results, Exports, and Isolated Custom Simulation Runner workbench page."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.components.charts import export_correlation_png, export_graph_png
from dashboard.components.ui_blocks import (
    render_limitation_callout,
    render_section_header,
    render_telemetry_strip,
    render_workbench_header,
)
from dashboard.services.analytics import derive_research_findings
from dashboard.services.cache import get_cached_bundle, get_cached_metadata
from dashboard.services.data_loader import (
    discover_custom_runs,
    save_custom_experiment_run,
)
from dashboard.services.simulation_service import run_custom_correlation_study
from dashboard.styles.theme_tokens import PALETTE

bundle = get_cached_bundle()
meta = get_cached_metadata()
saved_runs_all = discover_custom_runs()

render_workbench_header(
    eyebrow="Research Results / Datasets, Exports & Reproducible Runner",
    title="Canonical Datasets, Publication Exports & Custom Runner",
    subtitle=(
        "Browse per-seed and summary CSV tables, export filtered CSVs and high-DPI PNG charts, "
        "inspect data-derived findings, and execute isolated multi-seed studies via src/dconn/."
    ),
    pills=[
        f"Valid CSVs: {bundle.valid_count}/{bundle.total_count}",
        f"Records: {meta.total_records:,}",
        f"Figures: {meta.figure_count}",
    ],
)

render_telemetry_strip(
    [
        ("Canonical CSVs", f"{bundle.valid_count}/{bundle.total_count}", "Read-only under results/", PALETTE["teal"]),
        ("Total records", f"{meta.total_records:,}", "Verified schema rows", PALETTE["blue"]),
        ("Figure assets", f"{meta.figure_count:02d}", "Pre-rendered + on-demand PNG", PALETTE["amber"]),
        ("Custom runs", f"{len(saved_runs_all):02d}", "Isolated in custom_runs/", PALETTE["rose"]),
    ]
)

tab_datasets, tab_figures, tab_runner = st.tabs(
    [
        "Datasets & CSV exports",
        "Exportable figures",
        "Run custom simulation",
    ],
    on_change="rerun",
)

if tab_datasets.open:
    with tab_datasets:
        with st.container(border=True, key="wb_rr_explorer"):
            render_section_header(
                "Dataset explorer and per-seed records",
                "Source CSVs under results/ are mounted read-only and never overwritten.",
            )

            dataset_map = {
                "Correlation summary": ("correlation_study_summary.csv", bundle.correlation_summary),
                "Correlation per-seed means": ("correlation_study_seed_means.csv", bundle.correlation_seed_means),
                "Correlation transitions": ("correlation_study_transitions.csv", bundle.correlation_transitions),
                "Graph reconstruction summary": ("graph_reconstruction_study_summary.csv", bundle.graph_summary),
                "Graph reconstruction per-seed runs": ("graph_reconstruction_study_runs.csv", bundle.graph_runs),
            }

            chosen_name = st.selectbox(
                "Select dataset",
                list(dataset_map.keys()),
                key="rr_dataset_choice",
            )
            csv_filename, df = dataset_map[chosen_name]

            if df.empty:
                st.warning(f"Dataset '{csv_filename}' is empty or failed validation.")
            else:
                f_col1, f_col2, f_col3 = st.columns(3)
                filtered = df.copy()

                if "scenario" in filtered.columns:
                    with f_col1:
                        sc_opts = sorted(filtered["scenario"].unique().tolist())
                        sc_pick = st.multiselect("Scenario", sc_opts, default=sc_opts, key="rr_sc_filter")
                        if sc_pick:
                            filtered = filtered[filtered["scenario"].isin(sc_pick)]

                if "node_count" in filtered.columns:
                    with f_col2:
                        nc_opts = sorted(filtered["node_count"].unique().tolist())
                        nc_pick = st.multiselect("Node count", nc_opts, default=nc_opts, key="rr_nc_filter")
                        if nc_pick:
                            filtered = filtered[filtered["node_count"].isin(nc_pick)]

                if "seed" in filtered.columns:
                    with f_col3:
                        seed_opts = sorted(filtered["seed"].unique().tolist())
                        seed_pick = st.multiselect("Seed", seed_opts, default=seed_opts, key="rr_seed_filter")
                        if seed_pick:
                            filtered = filtered[filtered["seed"].isin(seed_pick)]

                st.caption(f"Showing {len(filtered):,} of {len(df):,} rows from {csv_filename}.")
                st.dataframe(
                    filtered,
                    hide_index=True,
                    width="stretch",
                    height=340,
                    alt=f"Filtered table for {csv_filename}",
                )

                dl_c1, dl_c2 = st.columns(2)
                with dl_c1:
                    st.download_button(
                        f"Download filtered CSV ({len(filtered)} rows)",
                        data=filtered.to_csv(index=False).encode("utf-8"),
                        file_name=f"filtered_{csv_filename}",
                        mime="text/csv",
                        icon=":material/download:",
                        key="rr_dl_filtered",
                        width="stretch",
                    )
                with dl_c2:
                    st.download_button(
                        f"Download full {csv_filename}",
                        data=df.to_csv(index=False).encode("utf-8"),
                        file_name=csv_filename,
                        mime="text/csv",
                        icon=":material/file_save:",
                        key="rr_dl_full",
                        width="stretch",
                    )

        st.space("small")
        with st.container(border=True, key="wb_rr_observations"):
            render_section_header(
                "Data-derived research observations",
                "Automatically calculated from the loaded CSV summaries.",
            )
            findings = derive_research_findings(bundle)
            if findings:
                obs_df = pd.DataFrame(findings)
                st.dataframe(
                    obs_df,
                    hide_index=True,
                    width="stretch",
                    alt="Research observations derived from loaded experimental CSV datasets",
                )

if tab_figures.open:
    with tab_figures:
        render_section_header(
            "On-demand high-DPI figure generator",
            "Export dark-themed PNG charts matching the active dataset filters.",
        )

        exp_c1, exp_c2 = st.columns(2, gap="medium")
        with exp_c1:
            with st.container(border=True, key="wb_rr_corr_export"):
                st.markdown("**Identity correlation PNG export**")
                if bundle.correlation_summary.empty:
                    st.warning("Correlation summary CSV unavailable.")
                else:
                    exp_attack = st.selectbox(
                        "Attack model",
                        meta.correlation_attacks,
                        key="rr_exp_attack",
                    )
                    exp_jitter = st.segmented_control(
                        "Timing jitter (simulation units)",
                        meta.timing_jitters or [0.0],
                        default=(meta.timing_jitters[0] if meta.timing_jitters else 0.0),
                        required=True,
                        key="rr_exp_jitter",
                    )
                    corr_png = export_correlation_png(
                        bundle.correlation_summary,
                        attack=str(exp_attack),
                        timing_jitter=float(exp_jitter),
                    )
                    st.image(
                        corr_png,
                        width="stretch",
                        alt=f"Exported correlation chart for {exp_attack} at jitter {exp_jitter}",
                    )
                    st.download_button(
                        "Download correlation PNG",
                        data=corr_png,
                        file_name=f"dconn_{exp_attack}_jitter_{str(exp_jitter).replace('.', '_')}.png",
                        mime="image/png",
                        icon=":material/image:",
                        key="rr_dl_corr_png",
                        width="stretch",
                    )

        with exp_c2:
            with st.container(border=True, key="wb_rr_graph_export"):
                st.markdown("**Graph reconstruction PNG export**")
                if bundle.graph_summary.empty:
                    st.warning("Graph summary CSV unavailable.")
                else:
                    exp_metric = st.segmented_control(
                        "Graph metric",
                        ["f1_mean", "jaccard_mean"],
                        format_func=lambda m: "Mean F1-score" if m == "f1_mean" else "Mean Jaccard",
                        default="f1_mean",
                        required=True,
                        key="rr_exp_graph_metric",
                    )
                    graph_png = export_graph_png(
                        bundle.graph_summary,
                        metric=str(exp_metric),
                    )
                    st.image(
                        graph_png,
                        width="stretch",
                        alt=f"Exported announcement-based graph reconstruction {exp_metric} chart",
                    )
                    st.download_button(
                        "Download graph PNG",
                        data=graph_png,
                        file_name=f"dconn_graph_{exp_metric}.png",
                        mime="image/png",
                        icon=":material/image:",
                        key="rr_dl_graph_png",
                        width="stretch",
                    )

        st.space("small")
        render_section_header(
            "Pre-generated study figures",
            f"Discovered {len(bundle.figures)} figure files in results/figures/.",
        )
        if not bundle.figures:
            st.info("No pre-generated image files found in results/figures/.")
        else:
            fig_cols = st.columns(2, gap="medium")
            for idx, fig_path in enumerate(bundle.figures):
                with fig_cols[idx % 2]:
                    with st.container(border=True, key=f"wb_rr_fig_{idx}"):
                        st.markdown(f"**{fig_path.name}**")
                        raw_bytes = fig_path.read_bytes()
                        st.image(raw_bytes, width="stretch", alt=f"Pre-generated figure {fig_path.stem}")
                        st.download_button(
                            f"Download {fig_path.name}",
                            data=raw_bytes,
                            file_name=fig_path.name,
                            mime="image/png",
                            key=f"dl_existing_fig_{idx}",
                            width="stretch",
                        )

if tab_runner.open:
    with tab_runner:
        with st.container(border=True, key="wb_rr_runner_panel"):
            render_section_header(
                "Isolated custom simulation runner",
                "Executes dconn.experiments.run_multi_epoch_suite and stores outputs separately in results/processed/custom_runs/.",
            )

            with st.form("custom_sim_form"):
                rc1, rc2, rc3 = st.columns(3)
                with rc1:
                    node_choice = st.multiselect(
                        "Node counts (2 - 60 recommended for interactive speed)",
                        [6, 10, 16, 25, 40, 50],
                        default=[10, 25],
                    )
                    seed_choice = st.multiselect(
                        "Topology seeds",
                        [11, 22, 33, 44, 55, 77, 99],
                        default=[11, 22],
                    )
                with rc2:
                    jitter_choice = st.multiselect(
                        "Timing jitter (simulation units)",
                        [0.0, 0.1, 0.2, 0.35],
                        default=[0.0, 0.2],
                    )
                    num_epochs = st.slider("Number of epochs", 2, 6, 4)
                with rc3:
                    ttl_val = st.slider("Flood TTL", 2, 15, 10)
                    tol_val = st.slider("Timing tolerance (simulation units)", 0.0, 1.0, 0.45, step=0.05)

                save_run = st.checkbox(
                    "Save results to results/processed/custom_runs/ (never modifies canonical CSVs)",
                    value=True,
                )
                submitted = st.form_submit_button("Run simulation suite", type="primary", icon=":material/play_arrow:")

            if submitted:
                if not node_choice or not seed_choice or not jitter_choice:
                    st.error("Select at least one node count, one seed, and one timing jitter value.")
                else:
                    progress_bar = st.progress(0, text="Starting dconn multi-epoch suite...")
                    try:
                        def on_progress(done: int, total: int, label: str) -> None:
                            pct = int(100 * done / max(total, 1))
                            progress_bar.progress(pct, text=f"Running {done}/{total}: {label}")

                        epochs_tuple = tuple(range(int(num_epochs)))
                        custom_summary, custom_transitions = run_custom_correlation_study(
                            node_counts=tuple(sorted(int(n) for n in node_choice)),
                            seeds=tuple(sorted(int(s) for s in seed_choice)),
                            timing_jitters=tuple(sorted(float(j) for j in jitter_choice)),
                            epochs=epochs_tuple,
                            ttl=int(ttl_val),
                            transmission_delay=1.0,
                            approximate_timing_tolerance=float(tol_val),
                            progress_callback=on_progress,
                        )
                        progress_bar.progress(100, text="Simulation completed.")

                        st.session_state["last_custom_summary"] = custom_summary
                        st.session_state["last_custom_transitions"] = custom_transitions

                        if save_run and not custom_summary.empty:
                            saved_dir = save_custom_experiment_run(
                                custom_summary,
                                custom_transitions,
                                config={
                                    "node_counts": sorted(int(n) for n in node_choice),
                                    "seeds": sorted(int(s) for s in seed_choice),
                                    "timing_jitters": sorted(float(j) for j in jitter_choice),
                                    "epochs": list(epochs_tuple),
                                    "ttl": int(ttl_val),
                                    "approximate_timing_tolerance": float(tol_val),
                                },
                            )
                            st.success(f"Custom simulation saved separately to {saved_dir}")
                    except Exception as exc:
                        st.error(f"Simulation failed: {exc}")

            if "last_custom_summary" in st.session_state:
                c_sum = st.session_state["last_custom_summary"]
                if isinstance(c_sum, pd.DataFrame) and not c_sum.empty:
                    st.markdown("**Latest custom simulation summary**")
                    st.dataframe(c_sum, hide_index=True, width="stretch", alt="Latest custom simulation run summary")
                    st.download_button(
                        "Download custom summary CSV",
                        data=c_sum.to_csv(index=False).encode("utf-8"),
                        file_name="custom_correlation_summary.csv",
                        mime="text/csv",
                        icon=":material/download:",
                        key="rr_dl_custom_sum",
                    )

            saved_runs = discover_custom_runs()
            if saved_runs:
                st.space("small")
                st.markdown(f"**Saved custom runs ({len(saved_runs)})**")
                runs_table = pd.DataFrame(
                    [
                        {
                            "Run ID": r.get("run_id"),
                            "Created (UTC)": r.get("created_utc"),
                            "Node counts": str(r.get("node_counts")),
                            "Seeds": str(r.get("seeds")),
                            "Jitters": str(r.get("timing_jitters")),
                            "Tolerance": r.get("approximate_timing_tolerance"),
                        }
                        for r in saved_runs
                    ]
                )
                st.dataframe(runs_table, hide_index=True, width="stretch", alt="Saved custom simulation run history")

st.space("small")
render_limitation_callout(
    "Data integrity guarantee",
    [
        "All canonical research datasets in results/*.csv remain untouched.",
        "Custom runs executed from this interface are isolated under results/processed/custom_runs/.",
    ],
)
