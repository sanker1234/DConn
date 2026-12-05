"""Server-side Observer sanitization and Evaluator projection builders."""

from __future__ import annotations

from typing import Any

from dashboard.services.simulation_service import LiveGraphSnapshot
from dconn_api.schemas import (
    EvaluatorAttackMetrics,
    EvaluatorEdgeClassification,
    EvaluatorEpochDetail,
    EvaluatorIdentityInvestigationResponse,
    EvaluatorNode,
    EvaluatorSimulationResponse,
    EvaluatorTraceResponse,
    EvaluatorTransitionResult,
    IdentityInvestigationCreateRequest,
    IdentitySignatureEvidence,
    ObserverAnnouncement,
    ObserverEpochTimeline,
    ObserverIdentityInvestigationResponse,
    ObserverNode,
    ObserverSimulationResponse,
    ObserverTelemetry,
    ObserverTraceResponse,
    ObserverTransitionPredictions,
    ObserverTransmissionEvent,
    EvaluatorTransmissionEvent,
    Perspective,
    SimulationCreateRequest,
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

    msg_id = f"dconn-live-{snapshot.scenario}-e{snapshot.epoch}"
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
    return ObserverSimulationResponse(
        run_id=run_id,
        config=config,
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

    msg_id = f"dconn-live-{snapshot.scenario}-e{snapshot.epoch}"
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

    return EvaluatorSimulationResponse(
        run_id=run_id,
        perspective=perspective,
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
