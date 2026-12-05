"""OMNeT++/GNS3-style Object Navigator and Object Inspector with Observer/Evaluator isolation."""

from __future__ import annotations

import html
import pandas as pd
import streamlit as st

from dashboard.services.simulation_service import LiveGraphSnapshot


def _kv_html(key_label: str, value_text: str) -> str:
    return (
        f'<div class="dconn-kv-row">'
        f'<span class="dconn-kv-key">{html.escape(key_label)}</span>'
        f'<span class="dconn-kv-val">{html.escape(value_text)}</span>'
        f"</div>"
    )


def _find_node(snapshot: LiveGraphSnapshot, node_id: int) -> dict[str, object] | None:
    for node in snapshot.nodes:
        if int(node["id"]) == int(node_id):
            return node
    return snapshot.nodes[0] if snapshot.nodes else None


def _sync_selected_id(node_id: int) -> None:
    st.session_state["wb_selected_node"] = int(node_id)
    st.session_state["_wb_selected_node"] = int(node_id)
    st.session_state["ov_selected_node"] = int(node_id)
    st.session_state["wb_selection_kind"] = "node"
    st.session_state["_wb_selection_kind"] = "node"
    st.session_state["wb_selected_edge"] = None
    st.session_state["_wb_selected_edge"] = None


def _sync_selected_edge(edge_pair: tuple[int, int] | None) -> None:
    norm = tuple(sorted((int(edge_pair[0]), int(edge_pair[1])))) if edge_pair else None
    st.session_state["wb_selection_kind"] = "edge" if norm else "node"
    st.session_state["_wb_selection_kind"] = st.session_state["wb_selection_kind"]
    st.session_state["wb_selected_edge"] = norm
    st.session_state["_wb_selected_edge"] = norm


def render_object_navigator(
    snapshot: LiveGraphSnapshot,
    selected_node_id: int,
    *,
    perspective: str = "Observer (Public)",
    key_prefix: str = "ov_nav",
) -> int:
    """Render an OMNeT++/GNS3-style topology object tree respecting Observer privacy."""
    if not snapshot.nodes:
        return 0

    node_ids = [int(n["id"]) for n in snapshot.nodes]
    current_id = int(selected_node_id) if int(selected_node_id) in node_ids else node_ids[0]
    is_observer = perspective == "Observer (Public)"

    with st.container(border=True, key=f"{key_prefix}_dock"):
        scope_badge = (
            '<span class="dconn-scope-badge dconn-scope-badge--obs">Public</span>'
            if is_observer
            else '<span class="dconn-scope-badge dconn-scope-badge--eval">Evaluator</span>'
        )
        st.html(
            '<div class="dconn-dock-strip">'
            '<span class="dconn-dock-label">Object Navigator</span>'
            f"{scope_badge}"
            "</div>"
        )

        if is_observer:
            st.html(
                '<div class="dconn-tree-box">'
                '<div style="color:#DCE1EA;font-weight:600;">Observed Network</div>'
                f'<div style="padding-left:8px;">├─ senders ({len(snapshot.nodes)})</div>'
                f'<div style="padding-left:8px;">├─ inferred_links ({len(snapshot.inferred_edges)})</div>'
                f'<div style="padding-left:8px;">└─ tx_events ({len(snapshot.transmissions)})</div>'
                "</div>"
            )
            # Sort alphabetically by visible_id so internal node-0..N ordering is never leaked
            sorted_obs_nodes = sorted(
                snapshot.nodes,
                key=lambda n: (str(n.get("visible_id", "")), int(n["id"])),
            )
            vis_lookup = {str(n["visible_id"]): int(n["id"]) for n in sorted_obs_nodes}
            vis_options = [str(n["visible_id"]) for n in sorted_obs_nodes]
            cur_node = _find_node(snapshot, current_id)
            cur_vis = str(cur_node["visible_id"]) if cur_node else vis_options[0]

            nav_obs_key = f"{key_prefix}_obs_radio"
            last_sync_key = f"{key_prefix}_last_id"
            if st.session_state.get(last_sync_key) != current_id or st.session_state.get(nav_obs_key) not in vis_options:
                st.session_state[last_sync_key] = current_id
                st.session_state[nav_obs_key] = cur_vis

            def _on_nav_obs() -> None:
                picked = vis_lookup.get(str(st.session_state[nav_obs_key]))
                if picked is not None:
                    st.session_state[last_sync_key] = picked
                    _sync_selected_id(picked)

            def _fmt_obs(vis_id: str) -> str:
                node_obj = _find_node(snapshot, vis_lookup[vis_id])
                tx_c = int(node_obj.get("tx_count", 0)) if node_obj else 0
                ann = node_obj.get("announcement") if node_obj else None
                tag = "list" if isinstance(ann, dict) and "neighbours" in ann else "tok"
                short = vis_id[:11] + ".." if len(vis_id) > 11 else vis_id
                return f"{short} [{tx_c}tx · {tag}]"

            with st.container(height=395, border=False):
                chosen_vis = st.radio(
                    "Observed senders",
                    options=vis_options,
                    format_func=_fmt_obs,
                    key=nav_obs_key,
                    on_change=_on_nav_obs,
                    label_visibility="collapsed",
                )
            return vis_lookup[str(chosen_vis)]

        delivered_n = sum(1 for n in snapshot.nodes if n.get("delivered"))
        st.html(
            '<div class="dconn-tree-box">'
            f'<div style="color:#DCE1EA;font-weight:600;">Mesh ({snapshot.scenario} · E{snapshot.epoch})</div>'
            f'<div style="padding-left:8px;">├─ nodes ({delivered_n}/{len(snapshot.nodes)} dlv)</div>'
            f'<div style="padding-left:8px;">├─ truth_edges ({len(snapshot.ground_truth_edges)})</div>'
            f'<div style="padding-left:8px;">└─ inferred ({len(snapshot.inferred_edges)})</div>'
            "</div>"
        )

        nav_eval_key = f"{key_prefix}_eval_radio"
        last_sync_key = f"{key_prefix}_last_id"
        if st.session_state.get(last_sync_key) != current_id or st.session_state.get(nav_eval_key) not in node_ids:
            st.session_state[last_sync_key] = current_id
            st.session_state[nav_eval_key] = current_id

        def _on_nav_eval() -> None:
            picked = int(st.session_state[nav_eval_key])
            st.session_state[last_sync_key] = picked
            _sync_selected_id(picked)

        def _fmt_eval(nid: int) -> str:
            node_obj = _find_node(snapshot, nid)
            deg = node_obj.get("degree", 0) if node_obj else 0
            if nid == 0:
                return f"node-0 [SRC · d={deg}]"
            if node_obj and node_obj.get("delivered"):
                role_tag = "RLY" if int(node_obj.get("tx_count", 0)) > 0 else "DLV"
            else:
                role_tag = "UNR"
            return f"node-{nid} [{role_tag} · d={deg}]"

        with st.container(height=395, border=False):
            chosen_nid = st.radio(
                "Mesh nodes",
                options=node_ids,
                format_func=_fmt_eval,
                key=nav_eval_key,
                on_change=_on_nav_eval,
                label_visibility="collapsed",
            )
        return int(chosen_nid)


def _render_node_inspector_body(
    snapshot: LiveGraphSnapshot,
    current_id: int,
    *,
    is_observer: bool,
    key_prefix: str,
) -> int:
    """Render node selector and privacy-isolated node telemetry inside an active inspector container."""
    node_ids = [int(n["id"]) for n in snapshot.nodes]
    current_id = int(current_id) if int(current_id) in node_ids else node_ids[0]
    sorted_obs_nodes = sorted(
        snapshot.nodes,
        key=lambda n: (str(n.get("visible_id", "")), int(n["id"])),
    )
    vis_lookup = {str(n["visible_id"]): int(n["id"]) for n in sorted_obs_nodes}
    vis_options = [str(n["visible_id"]) for n in sorted_obs_nodes]

    last_canvas_key = f"{key_prefix}_last_canvas_id"
    eval_key = f"{key_prefix}_eval_select"
    obs_key = f"{key_prefix}_obs_select"

    if st.session_state.get(last_canvas_key) != current_id:
        st.session_state[last_canvas_key] = current_id
        st.session_state[eval_key] = current_id
        cur_node_sync = _find_node(snapshot, current_id)
        if cur_node_sync is not None and str(cur_node_sync["visible_id"]) in vis_options:
            st.session_state[obs_key] = str(cur_node_sync["visible_id"])

    if st.session_state.get(eval_key) not in node_ids:
        st.session_state[eval_key] = current_id
    if st.session_state.get(obs_key) not in vis_options:
        cur_node_sync = _find_node(snapshot, current_id)
        st.session_state[obs_key] = (
            str(cur_node_sync["visible_id"])
            if cur_node_sync and str(cur_node_sync["visible_id"]) in vis_options
            else vis_options[0]
        )

    def _on_eval_select() -> None:
        picked = int(st.session_state[eval_key])
        st.session_state[last_canvas_key] = picked
        _sync_selected_id(picked)

    def _on_obs_select() -> None:
        picked_vis = str(st.session_state[obs_key])
        if picked_vis in vis_lookup:
            picked = vis_lookup[picked_vis]
            st.session_state[last_canvas_key] = picked
            _sync_selected_id(picked)

    if is_observer:
        chosen_vis = st.selectbox(
            "Observed identity",
            options=vis_options,
            format_func=lambda v: f"{v[:18]}..." if len(v) > 18 else v,
            key=obs_key,
            on_change=_on_obs_select,
        )
        current_id = vis_lookup[str(chosen_vis)]
    else:
        current_id = int(
            st.selectbox(
                "Selected node (Evaluator)",
                options=node_ids,
                format_func=lambda nid: f"node-{nid} ({'Source' if nid == 0 else 'Mesh'})",
                key=eval_key,
                on_change=_on_eval_select,
            )
        )

    node = _find_node(snapshot, current_id)
    if node is None:
        return current_id

    vis_id = str(node.get("visible_id", ""))
    tx_count = int(node.get("tx_count", 0))
    ann = node.get("announcement")
    obs_events = sorted(
        [tx for tx in snapshot.transmissions if str(tx.get("sender_visible")) == vis_id],
        key=lambda tx: float(tx["time"]),
    )
    times_preview = (
        ", ".join(f"{float(tx['time']):.2f}u (T{int(tx['ttl'])})" for tx in obs_events[:4])
        + (f" (+{len(obs_events) - 4})" if len(obs_events) > 4 else "")
        if obs_events
        else "None observed"
    )

    if isinstance(ann, dict) and "neighbours" in ann and isinstance(ann["neighbours"], list):
        ann_mode = "Ordinary list"
        disclosed_list = [str(x) for x in ann["neighbours"]]
        disclosed_summary = f"{len(disclosed_list)} IDs" if disclosed_list else "0 IDs"
        disclosed_preview = ", ".join(
            (x[:10] + ".." if len(x) > 10 else x) for x in disclosed_list[:4]
        )
        if len(disclosed_list) > 4:
            disclosed_preview += f" (+{len(disclosed_list) - 4})"
    elif isinstance(ann, dict):
        ann_mode = "Restricted token"
        disclosed_summary = "Omitted"
        disclosed_preview = "Minimum-disclosure token (no neighbour list)"
    else:
        ann_mode = "None"
        disclosed_summary = "0"
        disclosed_preview = "No announcement recorded"

    obs_rows = "".join(
        [
            _kv_html("Visible ID", vis_id[:18] + (".." if len(vis_id) > 18 else "")),
            _kv_html("TX history", f"{tx_count} broadcasts"),
            _kv_html("Timestamps", times_preview),
            _kv_html("Announcement", ann_mode),
            _kv_html("Disclosed links", disclosed_summary),
        ]
    )

    obs_block = (
        '<div class="dconn-inspector-section">'
        '<div class="dconn-section-bar">'
        '<span class="dconn-scope-badge dconn-scope-badge--obs">Observer-visible</span>'
        '<span style="font-size:0.68rem;color:#7D8799;">Public signal only</span>'
        "</div>"
        f"{obs_rows}"
        f'<div class="dconn-inspector-note">{html.escape(disclosed_preview)}</div>'
        "</div>"
    )

    if is_observer:
        st.html(
            obs_block
            + '<div class="dconn-inspector-note">'
            "Receiver IDs, true node IDs, and unannounced mesh links are stripped in Observer (Public) mode."
            "</div>"
        )
        return current_id

    nid = int(node["id"])
    if nid == 0:
        role = "Flood source"
    elif node.get("delivered"):
        role = "Relay (forwards)" if tx_count > 0 else "Delivered leaf"
    else:
        role = "Unreached"

    deliv_t = node.get("delivery_time")
    deliv_str = f"{float(deliv_t):.2f} u" if deliv_t is not None else "Not reached"
    truth_nb = [str(x) for x in (node.get("neighbours") or [])]
    inf_nb = [str(x) for x in (node.get("inferred_neighbours") or [])]

    eval_rows = "".join(
        [
            _kv_html("True node ID", f"node-{nid}"),
            _kv_html("Role", role),
            _kv_html("Delivery sim time", deliv_str),
            _kv_html("Truth neighbours", ", ".join(truth_nb) if truth_nb else "None"),
            _kv_html("Inferred links", ", ".join(inf_nb) if inf_nb else "0 inferred"),
        ]
    )
    eval_block = (
        '<div class="dconn-inspector-section">'
        '<div class="dconn-section-bar">'
        '<span class="dconn-scope-badge dconn-scope-badge--eval">Evaluator truth</span>'
        '<span style="font-size:0.68rem;color:#7D8799;">Ground truth only</span>'
        "</div>"
        f"{eval_rows}"
        "</div>"
    )
    st.html(obs_block + eval_block)
    return current_id


def _render_edge_inspector_body(
    snapshot: LiveGraphSnapshot,
    selected_edge: tuple[int, int] | None,
    *,
    is_observer: bool,
    key_prefix: str,
) -> tuple[int, int] | None:
    """Render privacy-isolated edge selector and link telemetry inside an active inspector container."""
    node_by_id = {int(n["id"]): n for n in snapshot.nodes}
    inf_set = {tuple(sorted((int(u), int(v)))) for u, v in snapshot.inferred_edges}
    gt_set = {tuple(sorted((int(u), int(v)))) for u, v in snapshot.ground_truth_edges}

    if is_observer:
        if not inf_set:
            st.html(
                '<div class="dconn-inspector-section">'
                '<div class="dconn-section-bar">'
                '<span class="dconn-scope-badge dconn-scope-badge--obs">Observer-visible</span>'
                '<span style="font-size:0.68rem;color:#7D8799;">0 links</span>'
                "</div>"
                '<div class="dconn-inspector-note">'
                "No edges inferred in Observer (Public) mode because minimum-disclosure announcements omit neighbour lists."
                "</div>"
                "</div>"
            )
            return None

        # Canonical visible-ID ordering prevents internal node-0..N ordering leaks.
        obs_candidates: list[tuple[tuple[str, str], tuple[int, int]]] = []
        for u, v in inf_set:
            nu = node_by_id.get(u, {})
            nv = node_by_id.get(v, {})
            vu = str(nu.get("visible_id", ""))
            vv = str(nv.get("visible_id", ""))
            vis_pair = (vu, vv) if vu <= vv else (vv, vu)
            node_pair = (u, v) if vu <= vv else (v, u)
            obs_candidates.append((vis_pair, node_pair))
        obs_candidates.sort(key=lambda item: item[0])

        vis_to_pair = {f"{vp[0]}||{vp[1]}": tuple(sorted(npair)) for vp, npair in obs_candidates}
        vis_keys = list(vis_to_pair.keys())

        norm_sel = tuple(sorted((int(selected_edge[0]), int(selected_edge[1])))) if selected_edge else None
        cur_vis_key = next((k for k, p in vis_to_pair.items() if p == norm_sel), vis_keys[0])

        obs_edge_key = f"{key_prefix}_obs_edge_select"
        last_edge_key = f"{key_prefix}_last_edge"
        if st.session_state.get(last_edge_key) != norm_sel or st.session_state.get(obs_edge_key) not in vis_keys:
            st.session_state[last_edge_key] = vis_to_pair[cur_vis_key]
            st.session_state[obs_edge_key] = cur_vis_key

        def _on_obs_edge() -> None:
            picked = vis_to_pair.get(str(st.session_state[obs_edge_key]))
            st.session_state[last_edge_key] = picked
            _sync_selected_edge(picked)

        def _fmt_obs_edge(vk: str) -> str:
            a, b = vk.split("||", 1)
            return f"{a[:10]}.. <-> {b[:10]}.."

        chosen_vk = st.selectbox(
            "Observed link",
            options=vis_keys,
            format_func=_fmt_obs_edge,
            key=obs_edge_key,
            on_change=_on_obs_edge,
        )
        active_pair = vis_to_pair[str(chosen_vk)]
        u, v = active_pair
        nu = node_by_id.get(u, {})
        nv = node_by_id.get(v, {})
        vu = str(nu.get("visible_id", ""))
        vv = str(nv.get("visible_id", ""))
        ann_u = nu.get("announcement") or {}
        ann_v = nv.get("announcement") or {}
        u_lists_v = isinstance(ann_u, dict) and vv in (ann_u.get("neighbours") or [])
        v_lists_u = isinstance(ann_v, dict) and vu in (ann_v.get("neighbours") or [])
        disclosure = "Mutual (A<->B)" if (u_lists_v and v_lists_u) else "One-sided"

        obs_rows = "".join(
            [
                _kv_html("Endpoint A", vu[:16] + (".." if len(vu) > 16 else "")),
                _kv_html("Endpoint B", vv[:16] + (".." if len(vv) > 16 else "")),
                _kv_html("Inference basis", "Announcement list"),
                _kv_html("Disclosure", disclosure),
                _kv_html("Endpoint TXs", f"A={int(nu.get('tx_count', 0))} · B={int(nv.get('tx_count', 0))}"),
            ]
        )
        st.html(
            '<div class="dconn-inspector-section">'
            '<div class="dconn-section-bar">'
            '<span class="dconn-scope-badge dconn-scope-badge--obs">Observer-visible</span>'
            '<span style="font-size:0.68rem;color:#7D8799;">Public link only</span>'
            "</div>"
            f"{obs_rows}"
            "</div>"
            '<div class="dconn-inspector-note">'
            "Ground-truth existence, hidden links, and directional hop events are stripped in Observer (Public) mode."
            "</div>"
        )
        return active_pair

    all_eval_edges = sorted(gt_set | inf_set)
    if not all_eval_edges:
        st.info("No ground-truth or inferred edges present.")
        return None

    norm_sel = tuple(sorted((int(selected_edge[0]), int(selected_edge[1])))) if selected_edge else None
    cur_pair = norm_sel if norm_sel in all_eval_edges else all_eval_edges[0]

    eval_edge_key = f"{key_prefix}_eval_edge_select"
    last_edge_key = f"{key_prefix}_last_edge"
    if st.session_state.get(last_edge_key) != cur_pair or st.session_state.get(eval_edge_key) not in all_eval_edges:
        st.session_state[last_edge_key] = cur_pair
        st.session_state[eval_edge_key] = cur_pair

    def _on_eval_edge() -> None:
        picked = tuple(st.session_state[eval_edge_key])
        st.session_state[last_edge_key] = picked
        _sync_selected_edge(picked)

    def _fmt_eval_edge(pair: tuple[int, int]) -> str:
        in_gt = pair in gt_set
        in_inf = pair in inf_set
        tag = "TP" if (in_gt and in_inf) else "FP" if in_inf else "FN"
        return f"node-{pair[0]} <-> node-{pair[1]} [{tag}]"

    chosen_pair = st.selectbox(
        "Selected edge (Evaluator)",
        options=all_eval_edges,
        format_func=_fmt_eval_edge,
        key=eval_edge_key,
        on_change=_on_eval_edge,
    )
    u, v = int(chosen_pair[0]), int(chosen_pair[1])
    in_gt = (u, v) in gt_set
    in_inf = (u, v) in inf_set
    cls_label = (
        "True Positive (TP)" if (in_gt and in_inf)
        else "False Positive (FP)" if in_inf
        else "False Negative (FN)"
    )

    nu = node_by_id.get(u, {})
    nv = node_by_id.get(v, {})
    vu = str(nu.get("visible_id", ""))
    vv = str(nv.get("visible_id", ""))

    hops = [
        tx for tx in snapshot.transmissions
        if {int(tx["sender"]), int(tx["receiver"])} == {u, v}
    ]
    hops_preview = (
        ", ".join(f"{int(h['sender'])}->{int(h['receiver'])}@{float(h['time']):.2f}u" for h in hops[:3])
        + (f" (+{len(hops) - 3})" if len(hops) > 3 else "")
        if hops
        else "None in flood trace"
    )

    obs_rows = "".join(
        [
            _kv_html("Visible A", vu[:15] + (".." if len(vu) > 15 else "")),
            _kv_html("Visible B", vv[:15] + (".." if len(vv) > 15 else "")),
            _kv_html("Inferred", "Yes (announced)" if in_inf else "No (omitted)"),
        ]
    )
    eval_rows = "".join(
        [
            _kv_html("Endpoints", f"node-{u} <-> node-{v}"),
            _kv_html("Classification", cls_label),
            _kv_html("Truth edge", "Yes" if in_gt else "No"),
            _kv_html("Flood hops", hops_preview),
        ]
    )
    st.html(
        '<div class="dconn-inspector-section">'
        '<div class="dconn-section-bar">'
        '<span class="dconn-scope-badge dconn-scope-badge--obs">Observer-visible</span>'
        '<span style="font-size:0.68rem;color:#7D8799;">Public visibility</span>'
        "</div>"
        f"{obs_rows}"
        "</div>"
        '<div class="dconn-inspector-section">'
        '<div class="dconn-section-bar">'
        '<span class="dconn-scope-badge dconn-scope-badge--eval">Evaluator truth</span>'
        '<span style="font-size:0.68rem;color:#7D8799;">Ground truth + hops</span>'
        "</div>"
        f"{eval_rows}"
        "</div>"
    )
    return (u, v)


def render_node_inspector(
    snapshot: LiveGraphSnapshot,
    selected_node_id: int,
    *,
    perspective: str = "Observer (Public)",
    key_prefix: str = "ov_insp",
) -> int:
    """Render a compact right-side Object Inspector synced to the authoritative perspective."""
    if not snapshot.nodes:
        st.info("No nodes present in simulation snapshot.")
        return 0

    is_observer = perspective == "Observer (Public)"
    with st.container(border=True, key=f"{key_prefix}_panel"):
        scope_badge = (
            '<span class="dconn-scope-badge dconn-scope-badge--obs">Observer (Public)</span>'
            if is_observer
            else '<span class="dconn-scope-badge dconn-scope-badge--eval">Evaluator</span>'
        )
        st.html(
            '<div class="dconn-dock-strip">'
            '<span class="dconn-dock-label">Object Inspector</span>'
            f"{scope_badge}"
            "</div>"
        )
        return _render_node_inspector_body(
            snapshot,
            selected_node_id,
            is_observer=is_observer,
            key_prefix=key_prefix,
        )


def render_contextual_inspector(
    snapshot: LiveGraphSnapshot,
    selected_node_id: int,
    selected_edge: tuple[int, int] | None = None,
    selection_kind: str = "node",
    *,
    perspective: str = "Observer (Public)",
    key_prefix: str = "gp_insp",
) -> tuple[str, int, tuple[int, int] | None]:
    """Render Contextual Inspector switching cleanly between selected Node and selected Edge."""
    if not snapshot.nodes:
        st.info("No nodes present in simulation snapshot.")
        return "node", 0, None

    is_observer = perspective == "Observer (Public)"
    kind_key = f"{key_prefix}_target_kind"
    last_kind_key = f"{key_prefix}_last_kind"
    req_kind = "edge" if selection_kind == "edge" else "node"

    if st.session_state.get(last_kind_key) != req_kind or st.session_state.get(kind_key) not in ("node", "edge"):
        st.session_state[last_kind_key] = req_kind
        st.session_state[kind_key] = req_kind

    def _on_kind_change() -> None:
        chosen = str(st.session_state[kind_key] or "node")
        st.session_state[last_kind_key] = chosen
        st.session_state["wb_selection_kind"] = chosen
        st.session_state["_wb_selection_kind"] = chosen

    with st.container(border=True, key=f"{key_prefix}_panel"):
        scope_badge = (
            '<span class="dconn-scope-badge dconn-scope-badge--obs">Observer (Public)</span>'
            if is_observer
            else '<span class="dconn-scope-badge dconn-scope-badge--eval">Evaluator</span>'
        )
        st.html(
            '<div class="dconn-dock-strip">'
            '<span class="dconn-dock-label">Contextual Inspector</span>'
            f"{scope_badge}"
            "</div>"
        )
        active_kind = st.segmented_control(
            "Inspect target",
            ["node", "edge"],
            format_func=lambda k: {"node": "Node", "edge": "Edge"}[k],
            required=True,
            label_visibility="collapsed",
            key=kind_key,
            on_change=_on_kind_change,
        )
        active_kind_str = str(active_kind or "node")

        if active_kind_str == "edge":
            active_edge = _render_edge_inspector_body(
                snapshot,
                selected_edge,
                is_observer=is_observer,
                key_prefix=key_prefix,
            )
            return "edge", int(selected_node_id), active_edge

        active_node = _render_node_inspector_body(
            snapshot,
            selected_node_id,
            is_observer=is_observer,
            key_prefix=key_prefix,
        )
        return "node", active_node, selected_edge


def render_event_log(
    snapshot: LiveGraphSnapshot,
    selected_node_id: int | None = None,
    *,
    perspective: str = "Observer (Public)",
    key_prefix: str = "ov_log",
    expanded: bool = False,
) -> None:
    """Optional tabular FloodResult exporter kept for standalone inspection."""
    is_observer = perspective == "Observer (Public)"
    tx_total = len(snapshot.transmissions)
    title_scope = "Observer-visible" if is_observer else "Evaluator ground truth"
    with st.expander(
        f"Trace table ({title_scope}): {tx_total} events",
        expanded=expanded,
    ):
        selected_node = _find_node(snapshot, selected_node_id) if selected_node_id is not None else None
        selected_vis = str(selected_node["visible_id"]) if selected_node else None
        filter_selected = st.checkbox("Filter to selected sender", value=False, key=f"{key_prefix}_filter_sel")

        if not is_observer:
            rows = [
                {
                    "Hop #": idx + 1,
                    "Sim time (u)": float(tx["time"]),
                    "Sender node": f"node-{int(tx['sender'])}",
                    "Receiver node": f"node-{int(tx['receiver'])}",
                    "TTL": int(tx["ttl"]),
                    "Visible sender": str(tx["sender_visible"]),
                }
                for idx, tx in enumerate(snapshot.transmissions)
                if not (filter_selected and selected_node_id is not None and int(tx["sender"]) != int(selected_node_id))
            ]
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", height=210, alt="Evaluator FloodResult hop trace")
        else:
            rows = [
                {
                    "Event #": idx + 1,
                    "Sim time (u)": float(tx["time"]),
                    "Visible sender": str(tx["sender_visible"]),
                    "TTL": int(tx["ttl"]),
                    "Receiver": "Hidden",
                }
                for idx, tx in enumerate(snapshot.transmissions)
                if not (filter_selected and selected_vis is not None and str(tx["sender_visible"]) != selected_vis)
            ]
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", height=210, alt="Observer-visible transmission events")
