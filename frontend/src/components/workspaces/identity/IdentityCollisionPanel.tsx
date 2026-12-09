import { useMemo, useState } from "react";
import {
  analyzeEpochSignatureCollisions,
  shortIdentityChip,
  type SignatureGroupingMode,
} from "../../../utils/identityTimeline";
import type { IdentitySignatureEvidence } from "../../../types/api";

interface IdentityCollisionPanelProps {
  epochs: {
    epoch: number;
    signatures: IdentitySignatureEvidence[];
    identity_to_node?: Record<string, number>;
  }[];
  selectedEpoch: number;
  selectedVisibleId: string | null;
  isObserver: boolean;
  onSelectIdentity: (epoch: number, visibleId: string) => void;
}

export function IdentityCollisionPanel({
  epochs,
  selectedEpoch,
  selectedVisibleId,
  isObserver,
  onSelectIdentity,
}: IdentityCollisionPanelProps) {
  const [groupingMode, setGroupingMode] = useState<SignatureGroupingMode>("exact_timestamps");

  const activeEpObj = epochs.find((e) => e.epoch === selectedEpoch) ?? epochs[0];

  const analysis = useMemo(
    () =>
      activeEpObj
        ? analyzeEpochSignatureCollisions(
            activeEpObj.epoch,
            activeEpObj.signatures,
            groupingMode,
          )
        : null,
    [activeEpObj, groupingMode],
  );

  if (!activeEpObj || !analysis) {
    return (
      <div className="wb-note mono" style={{ padding: 10 }}>
        No epoch signature data available for collision analysis.
      </div>
    );
  }

  return (
    <div className="wb-id-analytics-pane">
      <div className="wb-id-collision-toolbar">
        <div className="wb-pill-toggle-group" role="group" aria-label="Collision Epoch Selector">
          {epochs.map((ep) => (
            <button
              key={ep.epoch}
              type="button"
              className={`wb-btn ${ep.epoch === activeEpObj.epoch ? "is-active" : ""}`}
              onClick={() => {
                const firstId = ep.signatures[0]?.visible_id;
                if (firstId) onSelectIdentity(ep.epoch, firstId);
              }}
            >
              Ep {ep.epoch}
            </button>
          ))}
        </div>

        <div className="wb-pill-toggle-group" role="group" aria-label="Signature Grouping Mode">
          <button
            type="button"
            className={`wb-btn ${groupingMode === "exact_timestamps" ? "is-active" : ""}`}
            onClick={() => setGroupingMode("exact_timestamps")}
          >
            Exact (TX · TTL · Times)
          </button>
          <button
            type="button"
            className={`wb-btn ${groupingMode === "interval_structure" ? "is-active" : ""}`}
            onClick={() => setGroupingMode("interval_structure")}
          >
            Interval Structure (TX · TTL · Δt)
          </button>
        </div>
      </div>

      <div className="wb-id-collision-kpis">
        <div className="wb-id-kpi-tile">
          <span className="wb-id-kpi-label">Distinct Groups</span>
          <span className="wb-id-kpi-val mono">{analysis.distinctGroups}</span>
        </div>
        <div className="wb-id-kpi-tile">
          <span className="wb-id-kpi-label">Singleton (Size=1)</span>
          <span className="wb-id-kpi-val mono">{analysis.singletonGroupCount}</span>
        </div>
        <div className="wb-id-kpi-tile">
          <span className="wb-id-kpi-label">Collision Groups (Size≥2)</span>
          <span className="wb-id-kpi-val mono">{analysis.collisionGroupCount}</span>
        </div>
        <div className="wb-id-kpi-tile">
          <span className="wb-id-kpi-label">In Collisions (Not Unique)</span>
          <span className="wb-id-kpi-val mono">
            {analysis.collidingIdentityCount}/{analysis.totalIdentities}
          </span>
        </div>
      </div>

      <div className="wb-id-analytics-explain mono">
        <strong>Unique signature:</strong> occurs once in Epoch {analysis.epoch} (isolated).{" "}
        <strong>Shared signature:</strong> identical signature observed across ≥2 IDs.{" "}
        <strong>Ambiguous candidate:</strong> ≥2 cross-epoch counterparts satisfy matching rules so
        the attacker abstains. <strong>No match:</strong> 0 valid counterparts. Anonymity-set size
        is a descriptive collision-group count, not a probability of anonymity or formal privacy
        guarantee.
      </div>

      {analysis.groups.length === 0 ? (
        <div className="wb-note mono" style={{ padding: 10 }}>
          No observed identities in Epoch {analysis.epoch}.
        </div>
      ) : (
        <div className="wb-id-table-scroll">
          <table className="wb-research-table wb-id-summary-table">
            <thead>
              <tr>
                <th>Status</th>
                <th>Group Size</th>
                <th>TX</th>
                <th>TTL Sequence</th>
                <th>{groupingMode === "exact_timestamps" ? "Timestamps" : "Intervals (Δt)"}</th>
                <th>Participating Identities</th>
              </tr>
            </thead>
            <tbody>
              {analysis.groups.map((grp) => (
                <tr key={grp.signatureKey}>
                  <td>
                    <span className={`wb-verdict-badge ${grp.isCollision ? "is-fn" : "is-tp"}`}>
                      {grp.isCollision ? "Shared Collision" : "Unique"}
                    </span>
                  </td>
                  <td className="mono num">{grp.size}</td>
                  <td className="mono num">{grp.txCount}</td>
                  <td className="mono">[{grp.ttlSequence.join(", ")}]</td>
                  <td className="mono">
                    {grp.timingValues.length > 0 ? `[${grp.timingValues.join(", ")}]` : "[] (1 tx)"}
                  </td>
                  <td>
                    <div className="wb-id-group-chips">
                      {grp.memberVisibleIds.map((vid) => {
                        const trueNid =
                          !isObserver && activeEpObj.identity_to_node
                            ? activeEpObj.identity_to_node[vid]
                            : undefined;
                        const isSel = vid === selectedVisibleId && activeEpObj.epoch === selectedEpoch;
                        return (
                          <button
                            key={vid}
                            type="button"
                            className={`wb-link-btn mono ${isSel ? "is-active" : ""}`}
                            title={vid}
                            onClick={() => onSelectIdentity(activeEpObj.epoch, vid)}
                          >
                            {shortIdentityChip(vid)}
                            {trueNid !== undefined ? ` (n${trueNid})` : ""}
                          </button>
                        );
                      })}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
