"""Server-side Observer sanitization and Evaluator projection builders."""

from __future__ import annotations

from typing import Any

from dconn_api.services.simulation_service import LiveGraphSnapshot
from dconn_api.schemas import (
    EvaluatorAnnouncementMetrics,
    EvaluatorAttackMetrics,
    EvaluatorEdgeClassification,
    EvaluatorEpochDetail,
    EvaluatorIdentityInvestigationResponse,
    EvaluatorJourneyEvent,
    EvaluatorNode,
    EvaluatorSimulationResponse,
    EvaluatorTTLCandidateEdge,
    EvaluatorTTLCandidateObservation,
    EvaluatorTTLInferenceResponse,
    EvaluatorTTLNode,
    EvaluatorTTLScenarioView,
    EvaluatorTTLTargetMetrics,
    EvaluatorTTLTargetView,
    EvaluatorTraceResponse,
    EvaluatorTransitionResult,
    IdentityInvestigationCreateRequest,
    IdentitySignatureEvidence,
    ObserverAnnouncement,
    ObserverEpochTimeline,
    ObserverIdentityInvestigationResponse,
    ObserverNode,
    ObserverSimulationConfig,
    ObserverSimulationResponse,
    ObserverTTLCandidateEdge,
    ObserverTTLCandidateObservation,
    ObserverTTLDiagnostics,
    ObserverTTLInferenceResponse,
    ObserverTTLScenarioView,
    ObserverTelemetry,
    ObserverTraceResponse,
    ObserverTransitionPredictions,
    ObserverTransmissionEvent,
    EvaluatorTransmissionEvent,
    Perspective,
    ScenarioCode,
    SimulationCreateRequest,
    TTLInferenceCreateRequest,
)


def _sanitize_announcement(raw: dict[str, Any] | None) -> ObserverAnnouncement | None:
    if not isinstance(raw, dict):
        return None
    neighbours = raw.get("neighbours")
    return ObserverAnnouncement(
        identity=str(raw["identity"]),
        epoch=int(raw["epoch"]),
        protocol_version=(int(raw["protocol_version"]) if "protocol_version" in raw and raw["protocol_version"] is not None else None),
        announcement_id=(str(raw["announcement_id"]) if "announcement_id" in raw and raw["announcement_id"] is not None else None),
        neighbours=([str(x) for x in neighbours] if isinstance(neighbours, list) else None),
    )


def _extract_signature_evidence(events: list[dict[str, Any]]) -> list[IdentitySignatureEvidence]:
    grouped: dict[str, list[tuple[float, int]]] = {}
    for ev in events:
        sender = str(ev["sender"])
        grouped.setdefault(sender, []).append((round(float(ev["time"]), 6), int(ev["ttl"])))

    evidence: list[IdentitySignatureEvidence] = []
    for visible_id in sorted(grouped):
        ordered = sorted(grouped[visible_id])
        timestamps = [t for t, _ in ordered]
        ttls = [ttl for _, ttl in ordered]
        intervals = [
            round(timestamps[i] - timestamps[i - 1], 6)
            for i in range(1, len(timestamps))
        ]
        evidence.append(
            IdentitySignatureEvidence(
                visible_id=visible_id,
                tx_count=len(ordered),
                ttl_sequence=ttls,
                timestamps=timestamps,
                intervals=intervals,
            )
        )
    return evidence


def project_observer_snapshot(
    *,
    run_id: str,
    config: SimulationCreateRequest,
    snapshot: LiveGraphSnapshot,
    announcements_raw: list[dict[str, Any]] | None = None,
    selected_edge: tuple[int, int] | None = None,
) -> ObserverSimulationResponse:
    """Strictly project a LiveGraphSnapshot into Observer-only response fields."""
    restricted = config.scenario in ("B2", "B3")
    raw_anns = (
        list(announcements_raw)
        if announcements_raw is not None
        else [dict(n["announcement"]) for n in snapshot.nodes if isinstance(n.get("announcement"), dict)]
    )
    sanitized_anns = sorted(
        (ann for ann in (_sanitize_announcement(a) for a in raw_anns) if ann is not None),
        key=lambda a: a.identity,
    )
    ann_by_identity = {ann.identity: ann for ann in sanitized_anns}

    # In B2/B3, minimum-disclosure announcement_id is domain-separated from visible_id.
    # Never join announcement_id to visible_id via evaluator identity_to_node; only nodes
    # that actually transmitted in observer_events have an observer-visible sender ID.
    visible_nodes = [
        n for n in snapshot.nodes
        if (not restricted) or int(n.get("tx_count", 0)) > 0
    ]

    # Sort strictly by visible_id so slot 0 never leaks node-0 / topology order.
    ordered_nodes = sorted(
        visible_nodes,
        key=lambda n: (str(n.get("visible_id", "")), int(n["id"])),
    )
    true_to_slot: dict[int, int] = {}
    obs_nodes: list[ObserverNode] = []

    for slot, node in enumerate(ordered_nodes):
        true_id = int(node["id"])
        true_to_slot[true_id] = slot
        vis_id = str(node["visible_id"])
        obs_nodes.append(
            ObserverNode(
                slot=slot,
                x=float(node["x"]),
                y=float(node["y"]),
                visible_id=vis_id,
                short_id=str(node["short_id"]),
                tx_count=int(node.get("tx_count", 0)),
                announcement=None if restricted else ann_by_identity.get(vis_id),
            )
        )

    sanitized_inferred = sorted(
        {
            (
                min(true_to_slot[int(u)], true_to_slot[int(v)]),
                max(true_to_slot[int(u)], true_to_slot[int(v)]),
            )
            for u, v in snapshot.inferred_edges
            if int(u) in true_to_slot and int(v) in true_to_slot and int(u) != int(v)
        }
    )

    inferred_true_pairs = {
        (min(int(u), int(v)), max(int(u), int(v)))
        for u, v in snapshot.inferred_edges
    }
    sanitized_selected_edge: tuple[int, int] | None = None
    if selected_edge is not None:
        su, sv = int(selected_edge[0]), int(selected_edge[1])
        pair = (min(su, sv), max(su, sv))
        if pair in inferred_true_pairs and su in true_to_slot and sv in true_to_slot:
            a, b = true_to_slot[su], true_to_slot[sv]
            sanitized_selected_edge = (min(a, b), max(a, b))

    msg_id = (
        getattr(snapshot, "message_id", "")
        or getattr(config, "message_id", None)
        or f"dconn-live-{snapshot.scenario}-e{snapshot.epoch}"
    )
    obs_txs = [
        ObserverTransmissionEvent(
            event_idx=idx + 1,
            sender_slot=true_to_slot[int(tx["sender"])],
            sender_visible=str(tx["sender_visible"]),
            ttl=int(tx["ttl"]),
            time=float(tx["time"]),
            message_id=msg_id,
        )
        for idx, tx in enumerate(snapshot.transmissions)
        if int(tx["sender"]) in true_to_slot
    ]

    disclosure_mode = (
        "minimum_disclosure_token"
        if restricted
        else "ordinary_list"
    )
    obs_config = ObserverSimulationConfig(
        scenario=config.scenario,
        node_count=config.node_count,
        seed=config.seed,
        epoch=config.epoch,
        ttl=config.ttl,
        transmission_delay=config.transmission_delay,
        timing_jitter=config.timing_jitter,
        extra_edge_probability=config.extra_edge_probability,
        message_id=msg_id,
    )
    return ObserverSimulationResponse(
        run_id=run_id,
        config=obs_config,
        nodes=obs_nodes,
        announcements=sanitized_anns,
        inferred_edges=sanitized_inferred,
        selected_edge=sanitized_selected_edge,
        transmissions=obs_txs,
        telemetry=ObserverTelemetry(
            observed_nodes=len(obs_nodes),
            inferred_link_count=len(sanitized_inferred),
            observed_tx_count=len(obs_txs),
            disclosure_mode=disclosure_mode,
        ),
    )


def project_evaluator_snapshot(
    *,
    run_id: str,
    perspective: Perspective,
    config: SimulationCreateRequest,
    snapshot: LiveGraphSnapshot,
    selected_edge: tuple[int, int] | None = None,
) -> EvaluatorSimulationResponse:
    """Build full Evaluator truth or overlay payload from LiveGraphSnapshot."""
    if perspective == "observer":
        raise ValueError("Observer perspective cannot use Evaluator projection")

    node_deliv_map = {
        int(n["id"]): n.get("delivery_time")
        for n in snapshot.nodes
    }

    gt_set = {(min(int(u), int(v)), max(int(u), int(v))) for u, v in snapshot.ground_truth_edges}
    inf_set = {(min(int(u), int(v)), max(int(u), int(v))) for u, v in snapshot.inferred_edges}

    edge_classes: list[EvaluatorEdgeClassification] = []
    if perspective == "evaluator_overlay":
        for u, v in sorted(gt_set | inf_set):
            in_gt = (u, v) in gt_set
            in_inf = (u, v) in inf_set
            status = "tp" if (in_gt and in_inf) else "fp" if in_inf else "fn"
            edge_classes.append(EvaluatorEdgeClassification(u=u, v=v, status=status))
    else:
        for u, v in sorted(gt_set):
            edge_classes.append(EvaluatorEdgeClassification(u=u, v=v, status="truth"))

    eval_selected_edge: tuple[int, int] | None = None
    if selected_edge is not None:
        pair = (min(int(selected_edge[0]), int(selected_edge[1])), max(int(selected_edge[0]), int(selected_edge[1])))
        if pair in (gt_set | inf_set):
            eval_selected_edge = pair

    msg_id = (
        getattr(snapshot, "message_id", "")
        or getattr(config, "message_id", None)
        or f"dconn-live-{snapshot.scenario}-e{snapshot.epoch}"
    )
    eval_txs = [
        EvaluatorTransmissionEvent(
            event_idx=idx + 1,
            sender=int(tx["sender"]),
            receiver=int(tx["receiver"]),
            sender_visible=str(tx["sender_visible"]),
            ttl=int(tx["ttl"]),
            time=float(tx["time"]),
            delivery_time=(
                float(node_deliv_map[int(tx["receiver"])])
                if node_deliv_map.get(int(tx["receiver"])) is not None
                else None
            ),
            message_id=msg_id,
        )
        for idx, tx in enumerate(snapshot.transmissions)
    ]

    eval_nodes = [
        EvaluatorNode(
            id=int(n["id"]),
            x=float(n["x"]),
            y=float(n["y"]),
            degree=int(n["degree"]),
            visible_id=str(n["visible_id"]),
            short_id=str(n["short_id"]),
            delivered=bool(n["delivered"]),
            delivery_time=(float(n["delivery_time"]) if n.get("delivery_time") is not None else None),
            neighbours=[int(nb) for nb in n.get("neighbours", [])],
            inferred_neighbours=[int(nb) for nb in n.get("inferred_neighbours", [])],
            tx_count=int(n.get("tx_count", 0)),
            announcement=n.get("announcement"),
        )
        for n in snapshot.nodes
    ]

    eval_journey = [
        EvaluatorJourneyEvent(
            seq=int(jev["seq"]),
            event_type=str(jev["event_type"]),  # type: ignore[arg-type]
            message_id=str(jev["message_id"]),
            node=int(jev["node"]),
            sender=int(jev["sender"]),
            receiver=(int(jev["receiver"]) if jev.get("receiver") is not None else None),
            sender_visible=str(jev["sender_visible"]),
            ttl=int(jev["ttl"]),
            time=float(jev["time"]),
            is_destination=bool(jev.get("is_destination", False)),
        )
        for jev in getattr(snapshot, "journey_events", [])
    ]

    return EvaluatorSimulationResponse(
        run_id=run_id,
        perspective=perspective,
        source_id=int(getattr(snapshot, "source_id", 0)),
        destination_id=getattr(snapshot, "destination_id", None),
        destination_reached=getattr(snapshot, "destination_reached", None),
        destination_delivery_time=getattr(snapshot, "destination_delivery_time", None),
        message_id=msg_id,
        payload_label=getattr(snapshot, "payload_label", None),
        first_arrival_parent=dict(getattr(snapshot, "first_arrival_parent", {})),
        first_arrival_tree_edges=list(getattr(snapshot, "first_arrival_tree_edges", [])),
        journey_events=eval_journey,
        config=config,
        nodes=eval_nodes,
        ground_truth_edges=[(int(u), int(v)) for u, v in snapshot.ground_truth_edges],
        inferred_edges=[(int(u), int(v)) for u, v in snapshot.inferred_edges],
        edge_classifications=edge_classes,
        selected_edge=eval_selected_edge,
        transmissions=eval_txs,
        metrics=dict(snapshot.metrics),
        delivery_ratio=float(snapshot.delivery_ratio),
        latency_stats=dict(snapshot.latency_stats),
        overhead=dict(snapshot.overhead),
        duplicate_drops=int(snapshot.duplicate_drops),
    )


def project_observer_trace(
    *,
    run_id: str,
    config: SimulationCreateRequest,
    snapshot: LiveGraphSnapshot,
    announcements_raw: list[dict[str, Any]] | None = None,
) -> ObserverTraceResponse:
    obs = project_observer_snapshot(
        run_id=run_id,
        config=config,
        snapshot=snapshot,
        announcements_raw=announcements_raw,
    )
    return ObserverTraceResponse(
        run_id=run_id,
        disclosure_mode=obs.telemetry.disclosure_mode,
        total_events=len(obs.transmissions),
        transmissions=obs.transmissions,
        announcements=obs.announcements,
    )


def project_evaluator_trace(
    *,
    run_id: str,
    perspective: Perspective,
    config: SimulationCreateRequest,
    snapshot: LiveGraphSnapshot,
) -> EvaluatorTraceResponse:
    ev = project_evaluator_snapshot(
        run_id=run_id,
        perspective=perspective,
        config=config,
        snapshot=snapshot,
    )
    announcements = [n.announcement for n in ev.nodes if n.announcement is not None]
    return EvaluatorTraceResponse(
        run_id=run_id,
        perspective=ev.perspective,
        total_events=len(ev.transmissions),
        transmissions=ev.transmissions,
        announcements=announcements,
    )


def project_observer_identity_investigation(
    *,
    investigation_id: str,
    config: IdentityInvestigationCreateRequest,
    multi_run: Any,
    corr_results: list[Any],
) -> ObserverIdentityInvestigationResponse:
    epochs_out: list[ObserverEpochTimeline] = []
    for epoch, sim_res in multi_run.epoch_results:
        safe_events = [
            {
                "sender": str(ev["sender"]),
                "message_id": str(ev["message_id"]),
                "ttl": int(ev["ttl"]),
                "time": float(ev["time"]),
            }
            for ev in sim_res.observer_events
        ]
        safe_events.sort(
            key=lambda ev: (
                float(ev["time"]),
                str(ev["sender"]),
                str(ev["message_id"]),
                int(ev["ttl"]),
            )
        )
        epochs_out.append(
            ObserverEpochTimeline(
                epoch=int(epoch),
                observed_events=safe_events,
                signatures=_extract_signature_evidence(safe_events),
            )
        )

    transitions_out = [
        ObserverTransitionPredictions(
            previous_epoch=int(t.previous_epoch),
            current_epoch=int(t.current_epoch),
            direct_predicted_links=sorted(tuple(pair) for pair in t.direct_predicted_links),
            exact_predicted_links=sorted(tuple(pair) for pair in t.predicted_links),
            approximate_predicted_links=sorted(tuple(pair) for pair in t.approximate_predicted_links),
        )
        for t in corr_results
    ]

    return ObserverIdentityInvestigationResponse(
        investigation_id=investigation_id,
        config=config,
        epochs=epochs_out,
        transitions=transitions_out,
    )


def project_evaluator_identity_investigation(
    *,
    investigation_id: str,
    perspective: Perspective,
    config: IdentityInvestigationCreateRequest,
    multi_run: Any,
    corr_results: list[Any],
) -> EvaluatorIdentityInvestigationResponse:
    if perspective == "observer":
        raise ValueError("Observer perspective cannot use Evaluator projection")

    epochs_out: list[EvaluatorEpochDetail] = []
    epoch_id_maps: dict[int, dict[str, int]] = {}
    for epoch, sim_res in multi_run.epoch_results:
        epoch_id_maps[int(epoch)] = {str(k): int(v) for k, v in sim_res.identity_to_node.items()}
        safe_events = [
            {
                "sender": str(ev["sender"]),
                "message_id": str(ev["message_id"]),
                "ttl": int(ev["ttl"]),
                "time": float(ev["time"]),
            }
            for ev in sim_res.observer_events
        ]
        safe_events.sort(
            key=lambda ev: (
                float(ev["time"]),
                str(ev["sender"]),
                str(ev["message_id"]),
                int(ev["ttl"]),
            )
        )
        epochs_out.append(
            EvaluatorEpochDetail(
                epoch=int(epoch),
                observed_events=safe_events,
                signatures=_extract_signature_evidence(safe_events),
                identity_to_node=epoch_id_maps[int(epoch)],
            )
        )

    transitions_out: list[EvaluatorTransitionResult] = []
    for t in corr_results:
        prev_epoch = int(t.previous_epoch)
        curr_epoch = int(t.current_epoch)
        prev_sigs = {s.visible_id for s in next(e.signatures for e in epochs_out if e.epoch == prev_epoch)}
        curr_sigs = {s.visible_id for s in next(e.signatures for e in epochs_out if e.epoch == curr_epoch)}
        prev_map = epoch_id_maps[prev_epoch]
        curr_map = epoch_id_maps[curr_epoch]
        true_links = sorted(
            (p, c)
            for p in prev_sigs
            for c in curr_sigs
            if p in prev_map and c in curr_map and prev_map[p] == curr_map[c]
        )

        def _m(m_obj: Any) -> EvaluatorAttackMetrics:
            return EvaluatorAttackMetrics(
                true_positives=int(m_obj.true_positives),
                false_positives=int(m_obj.false_positives),
                false_negatives=int(m_obj.false_negatives),
                precision=float(m_obj.precision),
                recall=float(m_obj.recall),
                f1_score=float(m_obj.f1_score),
            )

        transitions_out.append(
            EvaluatorTransitionResult(
                previous_epoch=prev_epoch,
                current_epoch=curr_epoch,
                direct_predicted_links=sorted(tuple(pair) for pair in t.direct_predicted_links),
                exact_predicted_links=sorted(tuple(pair) for pair in t.predicted_links),
                approximate_predicted_links=sorted(tuple(pair) for pair in t.approximate_predicted_links),
                true_links=true_links,
                direct_metrics=_m(t.direct_metrics),
                exact_metrics=_m(t.metrics),
                approximate_metrics=_m(t.approximate_metrics),
            )
        )

    return EvaluatorIdentityInvestigationResponse(
        investigation_id=investigation_id,
        perspective=perspective,
        config=config,
        epochs=epochs_out,
        transitions=transitions_out,
    )


def _supporting_observation_indices(ttl_result: Any) -> dict[tuple[str, str], list[int]]:
    resolved_cap = ttl_result.max_parent_candidates
    edge_obs: dict[tuple[str, str], list[int]] = {}
    for obs_idx, obs in enumerate(ttl_result.candidate_observations):
        parent_count = len(obs.candidate_parents)
        if parent_count == 0:
            continue
        if resolved_cap is not None and parent_count > resolved_cap:
            continue
        for parent_id in obs.candidate_parents:
            pair = tuple(sorted((str(parent_id), str(obs.child_identity))))
            edge_obs.setdefault(pair, []).append(obs_idx)
    return edge_obs


def _build_ttl_diagnostics_schema(diag: Any) -> ObserverTTLDiagnostics:
    return ObserverTTLDiagnostics(
        evaluated_child_events=int(diag.evaluated_child_events),
        no_candidate_events=int(diag.no_candidate_events),
        unique_candidate_events=int(diag.unique_candidate_events),
        ambiguous_events=int(diag.ambiguous_events),
        mean_candidate_set_size=float(diag.mean_candidate_set_size),
        max_candidate_set_size=int(diag.max_candidate_set_size),
        unique_candidate_fraction=float(diag.unique_candidate_fraction),
    )


def project_observer_ttl_inference(
    *,
    inference_id: str,
    config: TTLInferenceCreateRequest,
    graph: Any,
    scenarios: dict[str, Any],
    selected_edge: tuple[int, int] | None = None,
) -> ObserverTTLInferenceResponse:
    """Strictly project TTL inference outputs into Observer-only response fields."""
    scenario_views: dict[ScenarioCode, ObserverTTLScenarioView] = {}

    for sc_name in ("B0", "B1", "B2", "B3"):
        stored_sc = scenarios[sc_name]
        wr = stored_sc.workload_result
        ttl_res = stored_sc.ttl_result
        restricted = sc_name in ("B2", "B3")

        sanitized_anns = sorted(
            (ann for ann in (_sanitize_announcement(a) for a in wr.announcements) if ann is not None),
            key=lambda a: a.identity,
        )
        ann_by_identity = {ann.identity: ann for ann in sanitized_anns}

        tx_counts_by_vis: dict[str, int] = {}
        for ev in wr.observer_events:
            sender_vis = str(ev["sender"])
            tx_counts_by_vis[sender_vis] = tx_counts_by_vis.get(sender_vis, 0) + 1

        # B2/B3 must never link announcement_id tokens to silent nodes; include only
        # senders actually observed in observer_events. Sort strictly by visible_id.
        if restricted:
            visible_ids = sorted(tx_counts_by_vis.keys())
        else:
            visible_ids = sorted(set(tx_counts_by_vis.keys()) | set(ann_by_identity.keys()))

        vis_to_slot: dict[str, int] = {}
        obs_nodes: list[ObserverNode] = []
        for slot, vis_id in enumerate(visible_ids):
            vis_to_slot[vis_id] = slot
            node_idx = wr.identity_to_node.get(vis_id)
            attrs = graph.nodes[node_idx] if node_idx is not None and node_idx in graph else {}
            obs_nodes.append(
                ObserverNode(
                    slot=slot,
                    x=float(attrs.get("x", 0.5)),
                    y=float(attrs.get("y", 0.5)),
                    visible_id=vis_id,
                    short_id=vis_id[:12] + ("..." if len(vis_id) > 12 else ""),
                    tx_count=tx_counts_by_vis.get(vis_id, 0),
                    announcement=None if restricted else ann_by_identity.get(vis_id),
                )
            )

        obs_txs = [
            ObserverTransmissionEvent(
                event_idx=idx + 1,
                sender_slot=vis_to_slot[str(ev["sender"])],
                sender_visible=str(ev["sender"]),
                ttl=int(ev["ttl"]),
                time=float(ev["time"]),
                message_id=str(ev["message_id"]),
            )
            for idx, ev in enumerate(wr.observer_events)
            if str(ev["sender"]) in vis_to_slot
        ]

        edge_obs_map = _supporting_observation_indices(ttl_res)
        obs_observations = [
            ObserverTTLCandidateObservation(
                message_id=str(obs.message_id),
                child_slot=vis_to_slot[str(obs.child_identity)],
                child_visible=str(obs.child_identity),
                child_ttl=int(obs.child_ttl),
                child_time=float(obs.child_time),
                candidate_parent_slots=[vis_to_slot[str(p)] for p in obs.candidate_parents],
                candidate_parents=[str(p) for p in obs.candidate_parents],
                candidate_count=len(obs.candidate_parents),
            )
            for obs in ttl_res.candidate_observations
        ]

        obs_cand_edges: list[ObserverTTLCandidateEdge] = []
        cand_slot_pairs: set[tuple[int, int]] = set()
        for a_vis, b_vis in sorted(ttl_res.candidate_edges):
            sa = vis_to_slot[str(a_vis)]
            sb = vis_to_slot[str(b_vis)]
            if sa == sb:
                continue
            if sa < sb:
                u_slot, v_slot, u_vis, v_vis = sa, sb, str(a_vis), str(b_vis)
            else:
                u_slot, v_slot, u_vis, v_vis = sb, sa, str(b_vis), str(a_vis)
            pair_vis = (str(a_vis), str(b_vis))
            cand_slot_pairs.add((u_slot, v_slot))
            obs_cand_edges.append(
                ObserverTTLCandidateEdge(
                    u_slot=u_slot,
                    v_slot=v_slot,
                    u_visible=u_vis,
                    v_visible=v_vis,
                    support=int(ttl_res.candidate_edge_support.get(pair_vis, 0)),
                    fractional_weight=float(
                        ttl_res.candidate_edge_fractional_weight.get(pair_vis, 0.0)
                    ),
                    supporting_observation_indices=edge_obs_map.get(pair_vis, []),
                )
            )
        obs_cand_edges.sort(key=lambda e: (e.u_slot, e.v_slot))

        ann_inferred = sorted(
            {
                (
                    min(vis_to_slot[str(u)], vis_to_slot[str(v)]),
                    max(vis_to_slot[str(u)], vis_to_slot[str(v)]),
                )
                for u, v in wr.observer_result.inferred_edges
                if str(u) in vis_to_slot and str(v) in vis_to_slot and u != v
            }
        )

        obs_selected: tuple[int, int] | None = None
        if selected_edge is not None:
            cand_pair = (min(int(selected_edge[0]), int(selected_edge[1])), max(int(selected_edge[0]), int(selected_edge[1])))
            if cand_pair in cand_slot_pairs:
                obs_selected = cand_pair

        disclosure_mode = "minimum_disclosure_token" if restricted else "ordinary_list"
        scenario_views[sc_name] = ObserverTTLScenarioView(  # type: ignore[index]
            scenario=sc_name,  # type: ignore[arg-type]
            disclosure_mode=disclosure_mode,
            observed_nodes=len(obs_nodes),
            observed_tx_count=len(obs_txs),
            observed_announcements=len(sanitized_anns),
            nodes=obs_nodes,
            announcements=sanitized_anns,
            transmissions=obs_txs,
            resolved_max_parent_candidates=ttl_res.max_parent_candidates,
            min_delay=float(ttl_res.min_delay),
            max_delay=float(ttl_res.max_delay),
            diagnostics=_build_ttl_diagnostics_schema(ttl_res.diagnostics),
            candidate_observations=obs_observations,
            candidate_edges=obs_cand_edges,
            announcement_inferred_edges=ann_inferred,
            selected_edge=obs_selected,
        )

    return ObserverTTLInferenceResponse(
        inference_id=inference_id,
        config=config,
        scenarios=scenario_views,
    )


def _build_target_view(
    *,
    perspective: Perspective,
    target_name: str,
    target_edges_raw: set[tuple[int, int]],
    cand_node_edges: set[tuple[int, int]],
    metrics_dict: dict[str, Any],
) -> EvaluatorTTLTargetView:
    target_set = {(min(int(u), int(v)), max(int(u), int(v))) for u, v in target_edges_raw}
    classifications: list[EvaluatorEdgeClassification] = []
    if perspective == "evaluator_overlay":
        for u, v in sorted(target_set | cand_node_edges):
            in_target = (u, v) in target_set
            in_cand = (u, v) in cand_node_edges
            status = "tp" if (in_target and in_cand) else "fp" if in_cand else "fn"
            classifications.append(EvaluatorEdgeClassification(u=u, v=v, status=status))
    else:
        for u, v in sorted(target_set):
            classifications.append(EvaluatorEdgeClassification(u=u, v=v, status="truth"))

    return EvaluatorTTLTargetView(
        target=target_name,  # type: ignore[arg-type]
        target_edges=sorted(target_set),
        edge_classifications=classifications,
        metrics=EvaluatorTTLTargetMetrics(
            target=metrics_dict["target"],
            true_positives=int(metrics_dict["true_positives"]),
            false_positives=int(metrics_dict["false_positives"]),
            false_negatives=int(metrics_dict["false_negatives"]),
            precision=float(metrics_dict["precision"]),
            recall=float(metrics_dict["recall"]),
            f1_score=float(metrics_dict["f1_score"]),
            jaccard=float(metrics_dict["jaccard"]),
            inferred_edge_count=int(metrics_dict["inferred_edge_count"]),
            target_edge_count=int(metrics_dict["target_edge_count"]),
        ),
    )


def project_evaluator_ttl_inference(
    *,
    inference_id: str,
    perspective: Perspective,
    config: TTLInferenceCreateRequest,
    graph: Any,
    scenarios: dict[str, Any],
    selected_edge: tuple[int, int] | None = None,
) -> EvaluatorTTLInferenceResponse:
    """Build Evaluator TTL inference payload with strictly separated dual targets."""
    if perspective == "observer":
        raise ValueError("Observer perspective cannot use Evaluator TTL projection")

    scenario_views: dict[ScenarioCode, EvaluatorTTLScenarioView] = {}

    for sc_name in ("B0", "B1", "B2", "B3"):
        stored_sc = scenarios[sc_name]
        wr = stored_sc.workload_result
        ttl_res = stored_sc.ttl_result
        id_map: dict[str, int] = {str(k): int(v) for k, v in wr.identity_to_node.items()}

        node_to_vis: dict[int, str] = {}
        tx_counts: dict[int, int] = {int(n): 0 for n in graph.nodes}
        for ev in wr.observer_events:
            vis = str(ev["sender"])
            nid = id_map[vis]
            node_to_vis[nid] = vis
            tx_counts[nid] = tx_counts.get(nid, 0) + 1

        # Map announcement by node ID cleanly without conflating restricted token IDs
        node_to_ann: dict[int, dict[str, Any]] = {}
        for ann in wr.announcements:
            ident = str(ann["identity"])
            if ident in id_map:
                nid = id_map[ident]
                node_to_ann[nid] = dict(ann)
                if nid not in node_to_vis and sc_name in ("B0", "B1"):
                    node_to_vis[nid] = ident

        # Derive node visible_id fallback via identity_to_node inverse if silent leaf in B2/B3
        if len(node_to_vis) < graph.number_of_nodes():
            for ident, nid in id_map.items():
                if nid not in node_to_vis:
                    # Prefer flood sender identity over domain-separated announcement_id
                    if ident not in {str(a.get("announcement_id")) for a in wr.announcements}:
                        node_to_vis[nid] = ident

        edge_obs_map = _supporting_observation_indices(ttl_res)
        eval_observations = [
            EvaluatorTTLCandidateObservation(
                message_id=str(obs.message_id),
                child_id=id_map[str(obs.child_identity)],
                child_visible=str(obs.child_identity),
                child_ttl=int(obs.child_ttl),
                child_time=float(obs.child_time),
                candidate_parent_ids=[id_map[str(p)] for p in obs.candidate_parents],
                candidate_parents=[str(p) for p in obs.candidate_parents],
                candidate_count=len(obs.candidate_parents),
                true_first_arrival_parent=wr.first_arrival_parent.get(str(obs.message_id), {}).get(
                    id_map[str(obs.child_identity)]
                ),
            )
            for obs in ttl_res.candidate_observations
        ]

        eval_cand_edges: list[EvaluatorTTLCandidateEdge] = []
        cand_node_edges: set[tuple[int, int]] = set()
        cand_adj: dict[int, set[int]] = {int(n): set() for n in graph.nodes}
        for a_vis, b_vis in sorted(ttl_res.candidate_edges):
            ua = id_map[str(a_vis)]
            vb = id_map[str(b_vis)]
            if ua == vb:
                continue
            if ua < vb:
                u, v, u_vis, v_vis = ua, vb, str(a_vis), str(b_vis)
            else:
                u, v, u_vis, v_vis = vb, ua, str(b_vis), str(a_vis)
            pair_vis = (str(a_vis), str(b_vis))
            cand_node_edges.add((u, v))
            cand_adj.setdefault(u, set()).add(v)
            cand_adj.setdefault(v, set()).add(u)
            eval_cand_edges.append(
                EvaluatorTTLCandidateEdge(
                    u=u,
                    v=v,
                    u_visible=u_vis,
                    v_visible=v_vis,
                    support=int(ttl_res.candidate_edge_support.get(pair_vis, 0)),
                    fractional_weight=float(
                        ttl_res.candidate_edge_fractional_weight.get(pair_vis, 0.0)
                    ),
                    supporting_observation_indices=edge_obs_map.get(pair_vis, []),
                )
            )
        eval_cand_edges.sort(key=lambda e: (e.u, e.v))

        eval_nodes = []
        for nid in sorted(int(n) for n in graph.nodes):
            attrs = graph.nodes[nid]
            vis_id = node_to_vis.get(nid, f"node-{nid}")
            eval_nodes.append(
                EvaluatorTTLNode(
                    id=nid,
                    x=float(attrs.get("x", 0.5)),
                    y=float(attrs.get("y", 0.5)),
                    degree=int(graph.degree(nid)),
                    visible_id=vis_id,
                    short_id=vis_id[:12] + ("..." if len(vis_id) > 12 else ""),
                    tx_count=tx_counts.get(nid, 0),
                    neighbours=sorted(int(nb) for nb in graph.neighbors(nid)),
                    candidate_neighbours=sorted(cand_adj.get(nid, set())),
                    announcement=node_to_ann.get(nid),
                )
            )

        first_arrival_view = _build_target_view(
            perspective=perspective,
            target_name="first_arrival_forwarding_edges",
            target_edges_raw=wr.first_arrival_tree_edges,
            cand_node_edges=cand_node_edges,
            metrics_dict=stored_sc.dual_eval.first_arrival_forwarding_metrics,
        )
        physical_view = _build_target_view(
            perspective=perspective,
            target_name="physical_graph_edges",
            target_edges_raw=wr.ground_truth_edges,
            cand_node_edges=cand_node_edges,
            metrics_dict=stored_sc.dual_eval.physical_graph_metrics,
        )

        ann_m = stored_sc.announcement_metrics
        eval_selected: tuple[int, int] | None = None
        if selected_edge is not None:
            pair = (min(int(selected_edge[0]), int(selected_edge[1])), max(int(selected_edge[0]), int(selected_edge[1])))
            valid_union = (
                set(first_arrival_view.target_edges)
                | set(physical_view.target_edges)
                | cand_node_edges
            )
            if pair in valid_union:
                eval_selected = pair

        scenario_views[sc_name] = EvaluatorTTLScenarioView(  # type: ignore[index]
            scenario=sc_name,  # type: ignore[arg-type]
            nodes=eval_nodes,
            identity_to_node=id_map,
            resolved_max_parent_candidates=ttl_res.max_parent_candidates,
            min_delay=float(ttl_res.min_delay),
            max_delay=float(ttl_res.max_delay),
            diagnostics=_build_ttl_diagnostics_schema(ttl_res.diagnostics),
            candidate_observations=eval_observations,
            candidate_edges=eval_cand_edges,
            first_arrival_target=first_arrival_view,
            physical_target=physical_view,
            announcement_only_metrics=EvaluatorAnnouncementMetrics(
                true_positives=int(ann_m["true_positives"]),
                false_positives=int(ann_m["false_positives"]),
                false_negatives=int(ann_m["false_negatives"]),
                precision=float(ann_m["precision"]),
                recall=float(ann_m["recall"]),
                f1_score=float(ann_m["f1_score"]),
                jaccard=float(ann_m["jaccard"]),
            ),
            selected_edge=eval_selected,
        )

    return EvaluatorTTLInferenceResponse(
        inference_id=inference_id,
        perspective=perspective,
        config=config,
        scenarios=scenario_views,
    )
