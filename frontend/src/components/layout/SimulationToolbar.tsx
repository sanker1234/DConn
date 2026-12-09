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
            style={{ width: 92, accentColor: "var(--accent-primary)" }}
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
