import { PanelBottom, PanelLeft, PanelRight, Play } from "lucide-react";
import { SCENARIO_LABELS, type MetadataResponse, type ScenarioCode } from "../../types/api";
import { SCENARIO_CODES, useWorkbenchStore } from "../../store/workbenchStore";

interface SimulationToolbarProps {
  metadata?: MetadataResponse;
  isFetching: boolean;
  onRerun: () => void;
}

export function SimulationToolbar({
  metadata,
  isFetching,
  onRerun,
}: SimulationToolbarProps) {
  const config = useWorkbenchStore((s) => s.config);
  const updateConfig = useWorkbenchStore((s) => s.updateConfig);
  const navigatorOpen = useWorkbenchStore((s) => s.navigatorOpen);
  const inspectorOpen = useWorkbenchStore((s) => s.inspectorOpen);
  const consoleOpen = useWorkbenchStore((s) => s.consoleOpen);
  const toggleDock = useWorkbenchStore((s) => s.toggleDock);

  const seeds = metadata?.seeds?.length ? metadata.seeds : [11, 22, 33, 44, 55];
  const epochs = metadata?.epochs?.length ? metadata.epochs : [0, 1, 2, 3, 4];

  return (
    <div className="wb-sim-toolbar" role="region" aria-label="Simulation experiment controls">
      <div className="wb-toolbar-group">
        <label className="wb-field">
          <span>Scenario</span>
          <select
            className="wb-select"
            value={config.scenario}
            onChange={(e) => updateConfig({ scenario: e.target.value as ScenarioCode })}
          >
            {SCENARIO_CODES.map((sc) => (
              <option key={sc} value={sc}>
                {sc} — {SCENARIO_LABELS[sc].name}
              </option>
            ))}
          </select>
        </label>

        <label className="wb-field">
          <span>Nodes</span>
          <input
            type="range"
            min={6}
            max={100}
            step={2}
            value={config.node_count}
            onChange={(e) => updateConfig({ node_count: Number(e.target.value) })}
            style={{ width: 92, accentColor: "var(--accent-secondary)" }}
          />
          <span className="mono" style={{ minWidth: 24, color: "var(--text)" }}>
            {config.node_count}
          </span>
        </label>

        <label className="wb-field">
          <span>Seed</span>
          <select
            className="wb-select"
            value={config.seed}
            onChange={(e) => updateConfig({ seed: Number(e.target.value) })}
          >
            {seeds.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </label>

        <label className="wb-field">
          <span>Epoch</span>
          <select
            className="wb-select"
            value={config.epoch}
            onChange={(e) => updateConfig({ epoch: Number(e.target.value) })}
          >
            {epochs.map((ep) => (
              <option key={ep} value={ep}>
                {ep}
              </option>
            ))}
          </select>
        </label>

        <label className="wb-field">
          <span>TTL</span>
          <input
            type="number"
            min={1}
            max={50}
            className="wb-input"
            style={{ width: 50 }}
            value={config.ttl}
            onChange={(e) => {
              const v = Math.max(1, Math.min(50, Number(e.target.value) || 1));
              updateConfig({ ttl: v });
            }}
          />
        </label>

        <label className="wb-field">
          <span>Jitter</span>
          <select
            className="wb-select"
            value={config.timing_jitter}
            onChange={(e) => updateConfig({ timing_jitter: Number(e.target.value) })}
          >
            <option value={0}>0.00 u</option>
            <option value={0.2}>0.20 u</option>
            <option value={0.45}>0.45 u</option>
          </select>
        </label>

        <label className="wb-field" title="Message originating source node">
          <span>Src</span>
          <select
            className="wb-select"
            aria-label="Message source node"
            value={config.source_node_id ?? 0}
            onChange={(e) => updateConfig({ source_node_id: Number(e.target.value) })}
          >
            {Array.from({ length: config.node_count }, (_, idx) => (
              <option key={`src-${idx}`} value={idx}>
                node-{idx}
              </option>
            ))}
          </select>
        </label>

        <label className="wb-field" title="Optional intended destination node to evaluate delivery">
          <span>Dst</span>
          <select
            className="wb-select"
            aria-label="Intended destination node"
            value={
              config.destination_node_id !== null && config.destination_node_id !== undefined
                ? String(config.destination_node_id)
                : ""
            }
            onChange={(e) => {
              const raw = e.target.value;
              if (raw === "") {
                updateConfig({ destination_node_id: null });
                return;
              }
              const parsed = Number(raw);
              updateConfig({
                destination_node_id: Number.isInteger(parsed) ? parsed : null,
              });
            }}
          >
            <option value="">None (Broadcast)</option>
            {Array.from({ length: config.node_count }, (_, idx) => (
              <option key={`dst-${idx}`} value={String(idx)}>
                node-{idx}
              </option>
            ))}
          </select>
        </label>

        <label className="wb-field" title="Custom message ID (leave blank for deterministic auto-ID)">
          <span>Msg ID</span>
          <input
            type="text"
            className="wb-input"
            style={{ width: 72 }}
            maxLength={64}
            placeholder="auto"
            aria-label="Message identifier"
            value={config.message_id ?? ""}
            onChange={(e) => updateConfig({ message_id: e.target.value || null })}
          />
        </label>

        <label className="wb-field" title="Optional message payload label (Evaluator-only telemetry)">
          <span>Payload</span>
          <input
            type="text"
            className="wb-input"
            style={{ width: 92 }}
            maxLength={120}
            placeholder="optional"
            aria-label="Optional payload label"
            value={config.payload_label ?? ""}
            onChange={(e) => updateConfig({ payload_label: e.target.value || null })}
          />
        </label>

        <button
          type="button"
          className="wb-btn is-primary"
          onClick={onRerun}
          disabled={isFetching}
          title="Execute POST /api/v1/simulations"
        >
          <Play size={11} />
          <span>{isFetching ? "Running..." : "Run Sim"}</span>
        </button>
      </div>

      <div className="wb-toolbar-group">
        <button
          type="button"
          className={`wb-btn ${navigatorOpen ? "is-active" : ""}`}
          onClick={() => toggleDock("navigatorOpen")}
          title="Toggle Navigator pane"
        >
          <PanelLeft size={12} />
          <span>Navigator</span>
        </button>
        <button
          type="button"
          className={`wb-btn ${inspectorOpen ? "is-active" : ""}`}
          onClick={() => toggleDock("inspectorOpen")}
          title="Toggle Contextual Inspector pane"
        >
          <PanelRight size={12} />
          <span>Inspector</span>
        </button>
        <button
          type="button"
          className={`wb-btn ${consoleOpen ? "is-active" : ""}`}
          onClick={() => toggleDock("consoleOpen")}
          title="Toggle Event Console pane"
        >
          <PanelBottom size={12} />
          <span>Event Console</span>
        </button>
      </div>
    </div>
  );
}
