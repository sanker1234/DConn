import type { EvaluatorNode, ObserverNode, ScopedSimulationResponse } from "../../types/api";
import { useWorkbenchStore } from "../../store/workbenchStore";
import { formatCompactId } from "../../utils/topologyLayout";

interface ObjectNavigatorProps {
  data: ScopedSimulationResponse;
}

export function ObjectNavigator({ data }: ObjectNavigatorProps) {
  const selectedNodeId = useWorkbenchStore((s) => s.selectedNodeId);
  const selectedEdge = useWorkbenchStore((s) => s.selectedEdge);
  const selectNode = useWorkbenchStore((s) => s.selectNode);
  const selectEdge = useWorkbenchStore((s) => s.selectEdge);

  const isObserver = data.perspective === "observer";
  const selectedEdgeKey = selectedEdge
    ? `${Math.min(selectedEdge[0], selectedEdge[1])}-${Math.max(selectedEdge[0], selectedEdge[1])}`
    : null;

  return (
    <aside className="wb-dock" aria-label="Object Navigator">
      <div className="wb-dock-head">
        <span className="wb-dock-title">Object Navigator</span>
        <span className={`wb-scope-tag ${isObserver ? "is-obs" : "is-eval"}`}>
          {isObserver ? "Observer" : "Evaluator"}
        </span>
      </div>

      <div className="wb-dock-scroll">
        {isObserver ? (
          <>
            <div className="wb-tree-group">
              <div className="wb-tree-header">
                Observed Senders ({data.nodes.length})
              </div>
              {(data.nodes as ObserverNode[]).map((n) => (
                <button
                  key={`nav-obs-n-${n.slot}`}
                  type="button"
                  title={n.visible_id}
                  className={`wb-tree-item ${selectedEdge === null && selectedNodeId === n.slot ? "is-selected" : ""}`}
                  onClick={() => selectNode(n.slot)}
                >
                  <span>{formatCompactId(n.visible_id, "list")}</span>
                  <span style={{ color: "var(--text-muted)", flexShrink: 0 }}>{n.tx_count}tx</span>
                </button>
              ))}
            </div>

            <div className="wb-tree-group">
              <div className="wb-tree-header">
                Inferred Links ({data.inferred_edges.length})
              </div>
              {data.inferred_edges.length === 0 ? (
                <div className="wb-note">
                  {data.telemetry.disclosure_mode === "minimum_disclosure_token"
                    ? `0 links inferred. ${data.announcements.length} unlinked minimum-disclosure tokens observed.`
                    : "0 links inferred."}
                </div>
              ) : (
                data.inferred_edges.map(([u, v]) => {
                  const nu = (data.nodes as ObserverNode[]).find((x) => x.slot === u);
                  const nv = (data.nodes as ObserverNode[]).find((x) => x.slot === v);
                  const ek = `${Math.min(u, v)}-${Math.max(u, v)}`;
                  return (
                    <button
                      key={`nav-obs-e-${ek}`}
                      type="button"
                      title={`${nu?.visible_id ?? u} <-> ${nv?.visible_id ?? v}`}
                      className={`wb-tree-item ${selectedEdgeKey === ek ? "is-selected" : ""}`}
                      onClick={() => selectEdge([u, v])}
                    >
                      <span>
                        {formatCompactId(nu?.visible_id ?? String(u), "label")} ↔{" "}
                        {formatCompactId(nv?.visible_id ?? String(v), "label")}
                      </span>
                      <span style={{ color: "var(--accent-secondary-text)" }}>inf</span>
                    </button>
                  );
                })
              )}
            </div>
          </>
        ) : (
          <>
            <div className="wb-tree-group">
              <div className="wb-tree-header">
                Mesh Nodes ({data.nodes.length})
              </div>
              {(data.nodes as EvaluatorNode[]).map((n) => {
                const sourceId = data.source_id ?? 0;
                const destinationId = data.destination_id ?? null;
                const role =
                  n.id === sourceId && n.id === destinationId
                    ? "SRC+DST"
                    : n.id === sourceId
                      ? "SRC"
                      : destinationId !== null && n.id === destinationId
                        ? n.delivered
                          ? "DST✓"
                          : "DST✕"
                        : n.delivered
                          ? n.tx_count > 0
                            ? "RLY"
                            : "DLV"
                          : "UNR";
                return (
                  <button
                    key={`nav-ev-n-${n.id}`}
                    type="button"
                    title={`node-${n.id} (${n.visible_id})`}
                    className={`wb-tree-item ${selectedEdge === null && selectedNodeId === n.id ? "is-selected" : ""}`}
                    onClick={() => selectNode(n.id)}
                  >
                    <span>node-{n.id}</span>
                    <span style={{ color: "var(--text-muted)" }}>
                      {role} · d={n.degree}
                    </span>
                  </button>
                );
              })}
            </div>

            <div className="wb-tree-group">
              <div className="wb-tree-header">
                Links ({data.edge_classifications.length})
              </div>
              {data.edge_classifications.map((ec) => {
                const ek = `${Math.min(ec.u, ec.v)}-${Math.max(ec.u, ec.v)}`;
                const badgeColor =
                  ec.status === "tp"
                    ? "var(--accent-secondary-text)"
                    : ec.status === "fp"
                    ? "var(--danger-text)"
                    : "var(--text-muted)";
                return (
                  <button
                    key={`nav-ev-e-${ek}`}
                    type="button"
                    title={`node-${ec.u} <-> node-${ec.v} (${ec.status.toUpperCase()})`}
                    className={`wb-tree-item ${selectedEdgeKey === ek ? "is-selected" : ""}`}
                    onClick={() => selectEdge([ec.u, ec.v])}
                  >
                    <span>
                      node-{ec.u} ↔ node-{ec.v}
                    </span>
                    <span style={{ color: badgeColor, textTransform: "uppercase" }}>
                      {ec.status}
                    </span>
                  </button>
                );
              })}
            </div>
          </>
        )}
      </div>
    </aside>
  );
}
