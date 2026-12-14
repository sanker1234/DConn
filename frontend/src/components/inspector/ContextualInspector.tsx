import type {
  EvaluatorNode,
  EvaluatorSimulationResponse,
  ObserverNode,
  ObserverSimulationResponse,
  ScopedSimulationResponse,
} from "../../types/api";
import { useWorkbenchStore } from "../../store/workbenchStore";
import { extractFirstArrivalPath } from "../../utils/journeyFocus";
import { formatCompactId } from "../../utils/topologyLayout";

interface ContextualInspectorProps {
  data: ScopedSimulationResponse;
}

function KvRow({ k, v }: { k: string; v: string }) {
  return (
    <div className="wb-kv-row">
      <span className="wb-kv-k">{k}</span>
      <span className="wb-kv-v">{v}</span>
    </div>
  );
}

function ObserverSelectionView({ data }: { data: ObserverSimulationResponse }) {
  const selectedNodeId = useWorkbenchStore((s) => s.selectedNodeId);
  const selectedEdge = useWorkbenchStore((s) => s.selectedEdge);
  const selectNode = useWorkbenchStore((s) => s.selectNode);
  const selectEdge = useWorkbenchStore((s) => s.selectEdge);

  if (selectedEdge) {
    const [u, v] = selectedEdge;
    const nu = data.nodes.find((n) => n.slot === u);
    const nv = data.nodes.find((n) => n.slot === v);
    const uListsV = Boolean(
      nu?.announcement?.neighbours && nv && nu.announcement.neighbours.includes(nv.visible_id),
    );
    const vListsU = Boolean(
      nv?.announcement?.neighbours && nu && nv.announcement.neighbours.includes(nu.visible_id),
    );
    return (
      <>
        <div className="wb-kv-section">
          <div className="wb-kv-sec-head">
            <span className="wb-scope-tag is-obs">Observer-Visible Link</span>
            <span className="mono" style={{ fontSize: 10, color: "var(--text-muted)" }}>
              Inferred
            </span>
          </div>
          <KvRow k="Endpoint A" v={nu ? formatCompactId(nu.visible_id, "list") : `slot-${u}`} />
          <KvRow k="Endpoint B" v={nv ? formatCompactId(nv.visible_id, "list") : `slot-${v}`} />
          <KvRow k="Inference basis" v="Announcement list" />
          <KvRow
            k="Disclosure"
            v={uListsV && vListsU ? "Mutual (A <-> B)" : "One-sided"}
          />
          <KvRow
            k="Observed TXs"
            v={`A=${nu?.tx_count ?? 0} · B=${nv?.tx_count ?? 0}`}
          />
        </div>
        <div style={{ display: "flex", gap: 6, marginBottom: 8 }}>
          {nu && (
            <button type="button" className="wb-btn" onClick={() => selectNode(nu.slot)}>
              Inspect {formatCompactId(nu.visible_id, "label")}
            </button>
          )}
          {nv && (
            <button type="button" className="wb-btn" onClick={() => selectNode(nv.slot)}>
              Inspect {formatCompactId(nv.visible_id, "label")}
            </button>
          )}
        </div>
        <div className="wb-note">
          Ground-truth link status and directional packet hops are excluded by the backend in
          Observer (Public) mode.
        </div>
      </>
    );
  }

  const node: ObserverNode | undefined =
    data.nodes.find((n) => n.slot === selectedNodeId) ?? data.nodes[0];
  if (!node) {
    return <div className="wb-note">No observed senders in this trace.</div>;
  }

  const obsEvents = data.transmissions.filter((tx) => tx.sender_slot === node.slot);
  const timesPreview =
    obsEvents.length > 0
      ? obsEvents
          .slice(0, 3)
          .map((tx) => `${tx.time.toFixed(2)}u/T${tx.ttl}`)
          .join(", ") + (obsEvents.length > 3 ? ` (+${obsEvents.length - 3})` : "")
      : "None";

  const restricted = data.telemetry.disclosure_mode === "minimum_disclosure_token";
  const disclosedNeighbours = node.announcement?.neighbours;
  const adjacentEdges = data.inferred_edges.filter(
    ([eu, ev]) => eu === node.slot || ev === node.slot,
  );

  return (
    <>
      <div className="wb-kv-section">
        <div className="wb-kv-sec-head">
          <span className="wb-scope-tag is-obs">Observer-Visible Sender</span>
          <span className="mono" style={{ fontSize: 10, color: "var(--text-muted)" }}>
            Public Signal
          </span>
        </div>
        <KvRow k="Visible ID" v={formatCompactId(node.visible_id, "list")} />
        <KvRow k="TX broadcasts" v={`${node.tx_count}`} />
        <KvRow k="TX times" v={timesPreview} />
        <KvRow
          k="Announcement"
          v={
            restricted
              ? "Unlinked token pool"
              : disclosedNeighbours
              ? `Ordinary list (${disclosedNeighbours.length})`
              : "None"
          }
        />
      </div>

      {adjacentEdges.length > 0 && (
        <div className="wb-kv-section">
          <div className="wb-kv-sec-head">
            <span className="wb-dock-title">Inferred Links ({adjacentEdges.length})</span>
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 4, padding: "6px 8px" }}>
            {adjacentEdges.map(([eu, ev]) => {
              const otherSlot = eu === node.slot ? ev : eu;
              const other = data.nodes.find((x) => x.slot === otherSlot);
              return (
                <button
                  key={`adj-${eu}-${ev}`}
                  type="button"
                  className="wb-btn"
                  onClick={() => selectEdge([eu, ev])}
                >
                  ↔ {other ? formatCompactId(other.visible_id, "label") : otherSlot}
                </button>
              );
            })}
          </div>
        </div>
      )}

      <div className="wb-note">
        {restricted
          ? "In B2/B3, presence announcement tokens use a separate HMAC context and cannot be linked to flood sender IDs by an Observer."
          : "Receiver IDs, true node IDs, and unannounced mesh links are excluded in Observer (Public) mode."}
      </div>
    </>
  );
}

function EvaluatorSelectionView({ data }: { data: EvaluatorSimulationResponse }) {
  const selectedNodeId = useWorkbenchStore((s) => s.selectedNodeId);
  const selectedEdge = useWorkbenchStore((s) => s.selectedEdge);
  const selectNode = useWorkbenchStore((s) => s.selectNode);
  const selectEdge = useWorkbenchStore((s) => s.selectEdge);

  if (selectedEdge) {
    const [u, v] = selectedEdge;
    const cls = data.edge_classifications.find(
      (e) => Math.min(e.u, e.v) === Math.min(u, v) && Math.max(e.u, e.v) === Math.max(u, v),
    );
    const nu = data.nodes.find((n) => n.id === u);
    const nv = data.nodes.find((n) => n.id === v);
    const hops = data.transmissions.filter(
      (tx) =>
        (tx.sender === u && tx.receiver === v) || (tx.sender === v && tx.receiver === u),
    );

    return (
      <>
        <div className="wb-kv-section">
          <div className="wb-kv-sec-head">
            <span className="wb-scope-tag is-obs">Observer-Visible</span>
          </div>
          <KvRow k="Visible A" v={nu ? formatCompactId(nu.visible_id, "list") : String(u)} />
          <KvRow k="Visible B" v={nv ? formatCompactId(nv.visible_id, "list") : String(v)} />
          <KvRow k="Status" v={cls ? cls.status.toUpperCase() : "UNKNOWN"} />
        </div>
        <div className="wb-kv-section">
          <div className="wb-kv-sec-head">
            <span className="wb-scope-tag is-eval">Evaluator Truth</span>
          </div>
          <KvRow k="Endpoints" v={`node-${u} <-> node-${v}`} />
          <KvRow
            k="Recorded hops"
            v={
              hops.length > 0
                ? hops
                    .slice(0, 4)
                    .map((h) => `${h.sender}->${h.receiver}@${h.time.toFixed(2)}u`)
                    .join(", ")
                : "None in flood"
            }
          />
        </div>
        <div style={{ display: "flex", gap: 6, marginTop: 4 }}>
          <button type="button" className="wb-btn" onClick={() => selectNode(u)}>
            Inspect node-{u}
          </button>
          <button type="button" className="wb-btn" onClick={() => selectNode(v)}>
            Inspect node-{v}
          </button>
        </div>
      </>
    );
  }

  const node: EvaluatorNode | undefined =
    data.nodes.find((n) => n.id === selectedNodeId) ?? data.nodes[0];
  if (!node) return null;

  const sourceId = data.source_id ?? 0;
  const destinationId = data.destination_id ?? null;
  const parentNode = data.first_arrival_parent?.[node.id];
  const role =
    node.id === sourceId && node.id === destinationId
      ? "Source + Destination"
      : node.id === sourceId
        ? "Flood source"
        : destinationId !== null && node.id === destinationId
          ? node.delivered
            ? "Destination (Reached)"
            : "Destination (Not Reached)"
          : node.delivered
            ? node.tx_count > 0
              ? "Relay (forwards)"
              : "Delivered leaf"
            : "Unreached";

  const adjacentEdges = data.edge_classifications.filter(
    (ec) => ec.u === node.id || ec.v === node.id,
  );

  return (
    <>
      <div className="wb-kv-section">
        <div className="wb-kv-sec-head">
          <span className="wb-scope-tag is-obs">Observer-Visible</span>
        </div>
        <KvRow k="Visible ID" v={formatCompactId(node.visible_id, "list")} />
        <KvRow k="TX broadcasts" v={String(node.tx_count)} />
        <KvRow
          k="Announcement"
          v={
            node.announcement && Array.isArray(node.announcement.neighbours)
              ? `Ordinary (${node.announcement.neighbours.length} IDs)`
              : "Restricted token"
          }
        />
      </div>

      <div className="wb-kv-section">
        <div className="wb-kv-sec-head">
          <span className="wb-scope-tag is-eval">Evaluator Truth</span>
        </div>
        <KvRow k="True node ID" v={`node-${node.id}`} />
        <KvRow k="Role" v={role} />
        <KvRow
          k="First-arrival parent"
          v={parentNode !== undefined ? `node-${parentNode}` : node.id === sourceId ? "Origin" : "Unreached"}
        />
        <KvRow k="Truth degree" v={String(node.degree)} />
        <KvRow
          k="Delivery sim time"
          v={node.delivery_time !== null ? `${node.delivery_time.toFixed(4)} u` : "Not reached"}
        />
        <KvRow
          k="Truth neighbours"
          v={node.neighbours.length ? node.neighbours.join(", ") : "None"}
        />
        <KvRow
          k="Inferred links"
          v={node.inferred_neighbours.length ? node.inferred_neighbours.join(", ") : "0"}
        />
      </div>

      {adjacentEdges.length > 0 && (
        <div className="wb-kv-section">
          <div className="wb-kv-sec-head">
            <span className="wb-dock-title">Adjacent Edges ({adjacentEdges.length})</span>
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 4, padding: "6px 8px" }}>
            {adjacentEdges.map((ec) => {
              const other = ec.u === node.id ? ec.v : ec.u;
              return (
                <button
                  key={`ev-adj-${ec.u}-${ec.v}`}
                  type="button"
                  className="wb-btn"
                  onClick={() => selectEdge([ec.u, ec.v])}
                >
                  ↔ n{other} [{ec.status.toUpperCase()}]
                </button>
              );
            })}
          </div>
        </div>
      )}
    </>
  );
}

export function ContextualInspector({ data }: ContextualInspectorProps) {
  const inspectorTab = useWorkbenchStore((s) => s.inspectorTab);
  const setInspectorTab = useWorkbenchStore((s) => s.setInspectorTab);
  const isObserver = data.perspective === "observer";
  const extractedPath = extractFirstArrivalPath(data);

  return (
    <aside className="wb-dock" aria-label="Contextual Inspector">
      <div className="wb-dock-head">
        <span className="wb-dock-title">Contextual Inspector</span>
        <span className={`wb-scope-tag ${isObserver ? "is-obs" : "is-eval"}`}>
          {isObserver ? "Observer (Public)" : "Evaluator"}
        </span>
      </div>

      <div className="wb-insp-tabs" role="tablist">
        {(["selection", "announcements", "telemetry"] as const).map((tab) => (
          <button
            key={tab}
            type="button"
            className={`wb-insp-tab ${inspectorTab === tab ? "is-active" : ""}`}
            onClick={() => setInspectorTab(tab)}
          >
            {tab}
          </button>
        ))}
      </div>

      <div className="wb-dock-scroll">
        {inspectorTab === "selection" &&
          (isObserver ? (
            <ObserverSelectionView data={data} />
          ) : (
            <EvaluatorSelectionView data={data} />
          ))}

        {inspectorTab === "announcements" && (
          <div>
            {(isObserver
              ? data.announcements
              : (data.nodes as EvaluatorNode[])
                  .map((n) => n.announcement)
                  .filter((a): a is Record<string, unknown> => Boolean(a))
            ).map((ann, idx) => {
              const ident = String(ann.identity ?? "");
              const nbs = Array.isArray(ann.neighbours)
                ? (ann.neighbours as unknown[]).map((x) => formatCompactId(String(x), "label"))
                : null;
              return (
                <div key={`ann-${idx}`} className="wb-kv-section">
                  <KvRow k="Identity" v={formatCompactId(ident, "list")} />
                  <KvRow k="Epoch" v={String(ann.epoch ?? "")} />
                  {nbs !== null ? (
                    <KvRow k={`Neighbours (${nbs.length})`} v={nbs.join(", ") || "None"} />
                  ) : (
                    <KvRow k="Token" v="Minimum-disclosure (omits neighbours)" />
                  )}
                </div>
              );
            })}
          </div>
        )}

        {inspectorTab === "telemetry" &&
          (isObserver ? (
            <div className="wb-kv-section">
              <div className="wb-kv-sec-head">
                <span className="wb-scope-tag is-obs">Observer Scope</span>
              </div>
              <KvRow k="Observed senders" v={String(data.telemetry.observed_nodes)} />
              <KvRow k="Inferred links" v={String(data.telemetry.inferred_link_count)} />
              <KvRow k="Observed TXs" v={String(data.telemetry.observed_tx_count)} />
              <KvRow k="Announcements" v={String(data.announcements.length)} />
              <KvRow k="Disclosure" v={data.telemetry.disclosure_mode} />
            </div>
          ) : (
            <>
              <div className="wb-kv-section">
                <div className="wb-kv-sec-head">
                  <span className="wb-scope-tag is-eval">Message Journey Summary</span>
                </div>
                <KvRow k="Message ID" v={data.message_id ?? "N/A"} />
                <KvRow k="Payload label" v={data.payload_label ?? "None"} />
                <KvRow k="Source node" v={`node-${data.source_id ?? 0}`} />
                <KvRow
                  k="Intended destination"
                  v={
                    data.destination_id !== null && data.destination_id !== undefined
                      ? `node-${data.destination_id}`
                      : "Broadcast (none)"
                  }
                />
                <KvRow
                  k="Destination status"
                  v={
                    data.destination_id === null || data.destination_id === undefined
                      ? `Broadcast (${Math.round(data.delivery_ratio * data.nodes.length)}/${data.nodes.length} reached)`
                      : data.destination_reached
                        ? `Delivered @ ${data.destination_delivery_time !== null && data.destination_delivery_time !== undefined ? data.destination_delivery_time.toFixed(4) : "0.0000"} u`
                        : `Not reached (TTL=${data.config.ttl})`
                  }
                />
                <KvRow
                  k="Path hops"
                  v={
                    extractedPath.available
                      ? String(extractedPath.hopCount)
                      : extractedPath.reason === "unreachable"
                        ? "Not reached"
                        : "Broadcast"
                  }
                />
                <KvRow
                  k="First-arrival path"
                  v={
                    extractedPath.available
                      ? extractedPath.pathNodes.map((id) => `node-${id}`).join(" → ")
                      : extractedPath.reason === "unreachable"
                        ? "Destination Not Reached"
                        : "No destination selected"
                  }
                />
                <KvRow
                  k="Forwarding branches"
                  v={String(data.first_arrival_tree_edges?.length ?? 0)}
                />
                <KvRow
                  k="Journey timeline events"
                  v={String(data.journey_events?.length ?? 0)}
                />
              </div>

              <div className="wb-kv-section">
                <div className="wb-kv-sec-head">
                  <span className="wb-scope-tag is-eval">Evaluator Metrics</span>
                </div>
                <KvRow k="Delivery ratio" v={`${(data.delivery_ratio * 100).toFixed(1)}%`} />
                <KvRow
                  k="Mean latency"
                  v={
                    data.latency_stats.mean_latency !== null
                      ? `${data.latency_stats.mean_latency.toFixed(4)} u`
                      : "N/A"
                  }
                />
                <KvRow
                  k="P95 latency"
                  v={
                    data.latency_stats.p95_latency !== null
                      ? `${data.latency_stats.p95_latency.toFixed(4)} u`
                      : "N/A"
                  }
                />
                <KvRow k="Transmissions" v={String(data.overhead.transmissions)} />
                <KvRow k="Duplicate drops" v={String(data.duplicate_drops)} />
                <KvRow
                  k="TP / FP / FN"
                  v={`${data.metrics.true_positives} / ${data.metrics.false_positives} / ${data.metrics.false_negatives}`}
                />
                <KvRow k="Graph F1" v={data.metrics.f1_score.toFixed(4)} />
                <KvRow k="Jaccard" v={data.metrics.jaccard.toFixed(4)} />
              </div>

              <div className="wb-note">
                <strong>Perspective Separation:</strong> Observer sees only {data.transmissions.length} public TX events ({data.config.scenario}); destination, payload, suppression drops, and forwarding branches remain Evaluator-only.
              </div>
            </>
          ))}
      </div>
    </aside>
  );
}
