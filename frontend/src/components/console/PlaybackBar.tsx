import { Pause, Play, RotateCcw, SkipBack, SkipForward } from "lucide-react";
import { useMemo } from "react";
import type { ScopedSimulationResponse } from "../../types/api";
import { useWorkbenchStore } from "../../store/workbenchStore";
import {
  getOrderedTimelineEvents,
  resolveActiveStepEvent,
} from "../../utils/journeyFocus";

interface PlaybackBarProps {
  data: ScopedSimulationResponse;
  timelineMax: number;
}

export function PlaybackBar({ data, timelineMax }: PlaybackBarProps) {
  const playing = useWorkbenchStore((s) => s.playing);
  const setPlaying = useWorkbenchStore((s) => s.setPlaying);
  const simTime = useWorkbenchStore((s) => s.simTime);
  const setSimTime = useWorkbenchStore((s) => s.setSimTime);
  const selectedEventIdx = useWorkbenchStore((s) => s.selectedEventIdx);
  const selectEvent = useWorkbenchStore((s) => s.selectEvent);
  const speed = useWorkbenchStore((s) => s.speed);
  const setSpeed = useWorkbenchStore((s) => s.setSpeed);
  const resetPlayback = useWorkbenchStore((s) => s.resetPlayback);

  const journeyEvents = data.perspective !== "observer" ? data.journey_events : undefined;

  const distinctTimes = useMemo(() => {
    const set = new Set<number>();
    for (const tx of data.transmissions) set.add(tx.time);
    if (journeyEvents) {
      for (const je of journeyEvents) set.add(je.time);
    }
    return Array.from(set).sort((a, b) => a - b);
  }, [data.transmissions, journeyEvents]);

  const orderedEvents = useMemo(() => getOrderedTimelineEvents(data), [data]);
  const stepResolution = useMemo(
    () => resolveActiveStepEvent(data, simTime, selectedEventIdx),
    [data, simTime, selectedEventIdx],
  );

  const counts = useMemo(() => {
    let done = 0;
    let active = 0;
    let pending = 0;
    const dur = Math.max(0.25, data.config.transmission_delay * 0.85);
    for (const tx of data.transmissions) {
      if (simTime >= tx.time - 1e-6 && simTime <= tx.time + dur + 1e-6) {
        active += 1;
      } else if (simTime > tx.time + dur + 1e-6) {
        done += 1;
      } else {
        pending += 1;
      }
    }
    return { done, active, pending };
  }, [data.transmissions, data.config.transmission_delay, simTime]);

  const stepForward = () => {
    setPlaying(false);
    if (orderedEvents.length === 0) return;
    const curIdx = stepResolution.index;
    const nextIdx = curIdx >= 0 && curIdx + 1 < orderedEvents.length ? curIdx + 1 : 0;
    const nextEv = orderedEvents[nextIdx];
    selectEvent(nextEv.seq, Math.min(timelineMax, nextEv.time), nextEv.nodeKey);
  };

  const stepBackward = () => {
    setPlaying(false);
    if (orderedEvents.length === 0) return;
    const curIdx = stepResolution.index;
    const prevIdx = curIdx > 0 ? curIdx - 1 : 0;
    const prevEv = orderedEvents[prevIdx];
    selectEvent(prevEv.seq, Math.min(timelineMax, prevEv.time), prevEv.nodeKey);
  };

  return (
    <div className="wb-playback-bar" role="toolbar" aria-label="Simulation trace playback controls">
      <div className="wb-toolbar-group" style={{ gap: 4 }}>
        <button
          type="button"
          className={`wb-btn ${playing ? "is-primary" : ""}`}
          onClick={() => setPlaying(true)}
          title="Run trace replay"
        >
          <Play size={11} />
          <span>Run</span>
        </button>
        <button
          type="button"
          className={`wb-btn ${!playing ? "is-ochre" : ""}`}
          onClick={() => setPlaying(false)}
          title="Pause trace replay"
        >
          <Pause size={11} />
          <span>Pause</span>
        </button>
        <button
          type="button"
          className="wb-btn"
          onClick={stepBackward}
          title="Step back to previous event timestamp"
        >
          <SkipBack size={11} />
        </button>
        <button
          type="button"
          className="wb-btn"
          onClick={stepForward}
          title="Step forward to next event timestamp"
        >
          <SkipForward size={11} />
          <span>Step</span>
        </button>
        <button
          type="button"
          className="wb-btn"
          onClick={resetPlayback}
          title="Reset sim time to 0.0000 u"
        >
          <RotateCcw size={11} />
          <span>Reset</span>
        </button>

        <label className="wb-field" style={{ marginLeft: 4 }}>
          <span>Speed</span>
          <select
            className="wb-select"
            value={speed}
            onChange={(e) => setSpeed(Number(e.target.value) || 1)}
            aria-label="Playback speed"
          >
            <option value={0.5}>0.5x</option>
            <option value={1}>1x</option>
            <option value={2}>2x</option>
            <option value={4}>4x</option>
          </select>
        </label>
      </div>

      <div className="wb-timeline-track">
        <div className="wb-tick-layer" aria-hidden="true">
          {distinctTimes.map((t) => {
            const pct = timelineMax > 0 ? Math.min(100, Math.max(0, (t / timelineMax) * 100)) : 0;
            const isAct = Math.abs(simTime - t) <= 0.45 && simTime >= t - 0.05;
            return (
              <span
                key={`tk-${t}`}
                className={`wb-tick-mark ${isAct ? "is-active" : ""}`}
                style={{ left: `${pct.toFixed(2)}%` }}
              />
            );
          })}
        </div>
        <input
          type="range"
          min={0}
          max={1000}
          className="wb-scrubber"
          value={timelineMax > 0 ? Math.round((simTime / timelineMax) * 1000) : 0}
          onChange={(e) => {
            setPlaying(false);
            setSimTime((Number(e.target.value) / 1000) * timelineMax);
          }}
          aria-label="Simulation time scrubber"
        />
      </div>

      <div className="mono wb-clock-readout">
        <span style={{ color: "var(--text)", fontWeight: 600 }}>
          t={simTime.toFixed(4)}u
        </span>
        <span style={{ color: "var(--border-strong)" }}>|</span>
        <span style={{ color: "var(--text-dim)" }}>
          Done:{counts.done} · Act:{counts.active} · Wait:{counts.pending}
        </span>
        <span style={{ color: "var(--text-muted)", fontSize: 10 }}>
          Trace replay != physical BLE timing
        </span>
      </div>
    </div>
  );
}
