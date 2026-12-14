import { Eye, Play, ShieldAlert } from "lucide-react";
import { SCENARIO_CODES } from "../../../store/workbenchStore";
import type {
  Perspective,
  ScenarioCode,
  TTLInferenceConfig,
  TTLInferenceMode,
} from "../../../types/api";
import { SCENARIO_LABELS } from "../../../types/api";

interface TTLConfigurationPanelProps {
  draft: TTLInferenceConfig;
  errors: string[];
  isPending: boolean;
  queryError: Error | null;
  perspective: Perspective;
  disclosureMode?: "ordinary_list" | "minimum_disclosure_token";
  customModeActive?: boolean;
  customNodeCount?: number;
  onChangeDraft: (next: TTLInferenceConfig) => void;
  onSubmit: () => void;
}

export function TTLConfigurationPanel({
  draft,
  errors,
  isPending,
  queryError,
  perspective,
  disclosureMode,
  customModeActive = false,
  customNodeCount,
  onChangeDraft,
  onSubmit,
}: TTLConfigurationPanelProps) {
  const isObserver = perspective === "observer";
  const isKEnabled = draft.mode === "ambiguity_bounded";

  const handleModeChange = (mode: TTLInferenceMode) => {
    const maxK =
      mode === "unique_candidate_only"
        ? null
        : mode === "ambiguity_bounded"
          ? draft.max_parent_candidates && draft.max_parent_candidates >= 1
            ? draft.max_parent_candidates
            : 2
          : null;
    onChangeDraft({ ...draft, mode, max_parent_candidates: maxK });
  };

  return (
    <div className="wb-exp-param-strip">
      {/* Row 1: Graph + Workload Configuration + Primary Run Action */}
      <div className="wb-ttl-config-row">
        <div className="wb-ttl-config-group">
          <span className="wb-ttl-group-tag">Graph</span>
          <label className="wb-field">
            <span>Scenario</span>
            <select
              className="wb-select"
              style={{ maxWidth: 162 }}
              value={draft.scenario}
              onChange={(e) =>
                onChangeDraft({ ...draft, scenario: e.target.value as ScenarioCode })
              }
            >
              {SCENARIO_CODES.map((sc) => (
                <option key={sc} value={sc}>
                  {sc} · {SCENARIO_LABELS[sc].name}
                </option>
              ))}
            </select>
          </label>

          <label className="wb-field">
            <span>Nodes</span>
            <input
              type="number"
              className="wb-input mono"
              style={{ width: 52 }}
              min={2}
              max={100}
              disabled={customModeActive}
              value={customModeActive && customNodeCount !== undefined ? customNodeCount : draft.node_count}
              onChange={(e) =>
                onChangeDraft({ ...draft, node_count: Number(e.target.value) })
              }
            />
          </label>

          <label className="wb-field">
            <span>Seed</span>
            <input
              type="number"
              className="wb-input mono"
              style={{ width: 52 }}
              value={draft.seed}
              onChange={(e) =>
                onChangeDraft({ ...draft, seed: Number(e.target.value) })
              }
            />
          </label>

          <label className="wb-field">
            <span>Epoch</span>
            <input
              type="number"
              className="wb-input mono"
              style={{ width: 46 }}
              min={0}
              value={draft.epoch}
              onChange={(e) =>
                onChangeDraft({ ...draft, epoch: Number(e.target.value) })
              }
            />
          </label>

          <label className="wb-field">
            <span>Extra Edge P</span>
            <input
              type="number"
              className="wb-input mono"
              style={{ width: 54 }}
              min={0}
              max={1}
              step={0.05}
              disabled={customModeActive}
              value={draft.extra_edge_probability}
              onChange={(e) =>
                onChangeDraft({
                  ...draft,
                  extra_edge_probability: Number(e.target.value),
                })
              }
            />
          </label>
        </div>

        <div className="wb-ttl-config-group">
          <span className="wb-ttl-group-tag">Workload</span>
          <label className="wb-field">
            <span>Messages</span>
            <input
              type="number"
              className="wb-input mono"
              style={{ width: 46 }}
              min={1}
              max={12}
              value={draft.num_messages}
              onChange={(e) =>
                onChangeDraft({ ...draft, num_messages: Number(e.target.value) })
              }
            />
          </label>

          <label className="wb-field">
            <span>TTL</span>
            <input
              type="number"
              className="wb-input mono"
              style={{ width: 48 }}
              min={0}
              max={1000}
              value={draft.ttl}
              onChange={(e) =>
                onChangeDraft({ ...draft, ttl: Number(e.target.value) })
              }
            />
          </label>
        </div>

        <div className="wb-ttl-config-actions">
          <button
            type="button"
            className="wb-btn is-primary"
            disabled={errors.length > 0 || isPending}
            onClick={onSubmit}
          >
            <Play size={11} />
            <span>{isPending ? "Inferring..." : "Run TTL Inference"}</span>
          </button>
        </div>
      </div>

      {/* Row 2: Timing + Inference Settings + Perspective Scope */}
      <div className="wb-ttl-config-row">
        <div className="wb-ttl-config-group">
          <span className="wb-ttl-group-tag">Timing</span>
          <label className="wb-field">
            <span>Delay</span>
            <input
              type="number"
              className="wb-input mono"
              style={{ width: 50 }}
              min={0}
              step={0.1}
              value={draft.transmission_delay}
              onChange={(e) =>
                onChangeDraft({ ...draft, transmission_delay: Number(e.target.value) })
              }
            />
          </label>

          <label className="wb-field">
            <span>Jitter</span>
            <input
              type="number"
              className="wb-input mono"
              style={{ width: 50 }}
              min={0}
              step={0.05}
              value={draft.timing_jitter}
              onChange={(e) =>
                onChangeDraft({ ...draft, timing_jitter: Number(e.target.value) })
              }
            />
          </label>

          <label className="wb-field">
            <span>Padding</span>
            <input
              type="number"
              className="wb-input mono"
              style={{ width: 50 }}
              min={0}
              step={0.05}
              value={draft.delay_padding}
              onChange={(e) =>
                onChangeDraft({ ...draft, delay_padding: Number(e.target.value) })
              }
            />
          </label>
        </div>

        <div className="wb-ttl-config-group">
          <span className="wb-ttl-group-tag">Seeds</span>
          <label className="wb-field">
            <span>Timing Seed</span>
            <input
              type="number"
              className="wb-input mono"
              style={{ width: 56 }}
              value={draft.timing_seed}
              onChange={(e) =>
                onChangeDraft({ ...draft, timing_seed: Number(e.target.value) })
              }
            />
          </label>

          <label className="wb-field">
            <span>Workload Seed</span>
            <input
              type="number"
              className="wb-input mono"
              style={{ width: 56 }}
              value={draft.workload_seed}
              onChange={(e) =>
                onChangeDraft({ ...draft, workload_seed: Number(e.target.value) })
              }
            />
          </label>
        </div>

        <div className="wb-ttl-config-group">
          <span className="wb-ttl-group-tag">Inference</span>
          <label className="wb-field">
            <span>Inference Mode</span>
            <select
              className="wb-select"
              style={{ maxWidth: 205 }}
              value={draft.mode}
              onChange={(e) => handleModeChange(e.target.value as TTLInferenceMode)}
            >
              <option value="unique_candidate_only">unique_candidate_only (|P(v)| = 1)</option>
              <option value="ambiguity_bounded">ambiguity_bounded (1 ≤ |P(v)| ≤ K)</option>
              <option value="all_candidates">all_candidates (|P(v)| ≥ 1)</option>
            </select>
          </label>

          <label className="wb-field">
            <span>K Max Parents</span>
            <input
              type="number"
              className="wb-input mono"
              style={{ width: 46, opacity: isKEnabled ? 1 : 0.45 }}
              min={1}
              disabled={!isKEnabled}
              placeholder={
                draft.mode === "unique_candidate_only"
                  ? "1"
                  : draft.mode === "all_candidates"
                    ? "∞"
                    : "2"
              }
              value={isKEnabled ? (draft.max_parent_candidates ?? 2) : ""}
              onChange={(e) =>
                onChangeDraft({
                  ...draft,
                  max_parent_candidates:
                    e.target.value === "" ? null : Number(e.target.value),
                })
              }
            />
          </label>
        </div>

        <div className="wb-exp-status-right">
          {isObserver ? (
            <span className="wb-prov-badge is-obs">
              <Eye size={11} /> Observer Only ({disclosureMode ?? "..."})
            </span>
          ) : (
            <span className="wb-prov-badge is-eval">
              <ShieldAlert size={11} /> Evaluator ({perspective})
            </span>
          )}
        </div>
      </div>

      {errors.length > 0 ? (
        <div className="wb-inline-error mono" role="alert">
          {errors.join(" · ")}
        </div>
      ) : null}
      {queryError ? (
        <div className="wb-inline-error mono" role="alert">
          API Error: {queryError.message}
        </div>
      ) : null}
    </div>
  );
}
