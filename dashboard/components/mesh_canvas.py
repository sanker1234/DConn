"""Streamlit CCv2 2.5D mesh simulator workspace with Observer payload sanitization and Wireshark-style Event Console."""

from __future__ import annotations

import json

import streamlit as st

from dashboard.services.simulation_service import LiveGraphSnapshot

_MESH_CANVAS_HTML = """
<div class="dconn-wb-canvas-shell">
  <div class="dconn-wb-topbar">
    <div class="dconn-wb-title-wrap">
      <span class="dconn-wb-badge" id="canvas-badge">TRACE REPLAY</span>
      <span class="dconn-wb-canvas-title" id="canvas-title">Mesh topology</span>
      <span class="dconn-wb-scope-tag is-observer" id="canvas-scope-tag">Observer (Public only)</span>
    </div>
    <div class="dconn-wb-mode-group">
      <button type="button" class="dconn-wb-btn" id="btn-mode" title="Switch between Observer (Public), Evaluator Ground Truth, and Compare Overlay views">View: Observer (Public)</button>
      <button type="button" class="dconn-wb-btn" id="btn-proj" title="Toggle between 2.5D Isometric projection and 2D Planar coordinates">Proj: 2.5D Iso</button>
      <button type="button" class="dconn-wb-btn" id="btn-labels" title="Cycle node label display">Labels: Node ID</button>
      <button type="button" class="dconn-wb-btn" id="btn-dock" title="Show or hide the Event Console">Log: On</button>
    </div>
  </div>

  <div class="dconn-wb-toolbar" role="toolbar" aria-label="Completed simulation trace replay controls">
    <div class="dconn-wb-transport">
      <button type="button" class="dconn-wb-btn dconn-wb-btn--primary" id="btn-run" title="Run replay of recorded FloodResult transmissions">Run</button>
      <button type="button" class="dconn-wb-btn" id="btn-pause" title="Pause trace replay">Pause</button>
      <button type="button" class="dconn-wb-btn" id="btn-step" title="Step to next recorded transmission timestamp">Step</button>
      <button type="button" class="dconn-wb-btn" id="btn-reset" title="Reset trace replay to simulation time 0.0000">Reset</button>
      <label class="dconn-wb-inline-label" for="sel-speed">
        <span>Speed</span>
        <select id="sel-speed" class="dconn-wb-select" aria-label="Trace replay speed">
          <option value="0.5">0.5x</option>
          <option value="1" selected>1x</option>
          <option value="2">2x</option>
          <option value="4">4x</option>
        </select>
      </label>
    </div>

    <div class="dconn-wb-timeline-wrap">
      <div class="dconn-wb-timeline-top">
        <span class="dconn-wb-clock" id="sim-clock">Sim Time: 0.0000 u</span>
        <span class="dconn-wb-tx-states" id="tx-states">Done: 0 · Active: 0 · Pending: 0</span>
      </div>
      <div class="dconn-wb-ruler-box">
        <div class="dconn-wb-ticks" id="timeline-ticks" aria-hidden="true"></div>
        <input type="range" id="time-scrubber" class="dconn-wb-slider" min="0" max="1000" value="0" aria-label="Recorded simulation time scrubber" />
      </div>
    </div>

    <div class="dconn-wb-view-tools">
      <button type="button" class="dconn-wb-btn" id="btn-pkt" title="Toggle packet and broadcast wave animations">Pkt: On</button>
      <button type="button" class="dconn-wb-btn" id="btn-zoom-out" title="Zoom out">-</button>
      <button type="button" class="dconn-wb-btn" id="btn-zoom-in" title="Zoom in">+</button>
      <button type="button" class="dconn-wb-btn" id="btn-zoom-reset" title="Reset camera pan and zoom">1:1</button>
    </div>
  </div>

  <div class="dconn-wb-stage" id="canvas-stage">
    <canvas id="dconn-canvas" aria-label="2.5D isometric mesh topology visualization"></canvas>
    <div class="dconn-wb-hud-left" id="hud-proj-note">2.5D Iso projection of 2D topology coords</div>
    <div class="dconn-wb-hud-right" id="hud-zoom">Zoom: 1.00x</div>
    <div class="dconn-wb-tooltip" id="canvas-tooltip" hidden></div>
  </div>

  <div class="dconn-wb-legend" id="canvas-legend">
    <span class="dconn-wb-leg-item" data-leg="obs-node"><i class="dot dot-steel"></i>Normal (steel)</span>
    <span class="dconn-wb-leg-item" data-leg="obs-node"><i class="dot dot-active-tx"></i>Active TX (blue)</span>
    <span class="dconn-wb-leg-item" data-leg="eval-node"><i class="dot dot-source"></i>Source (teal)</span>
    <span class="dconn-wb-leg-item" data-leg="eval-node"><i class="dot dot-relay"></i>Relay (blue+ring)</span>
    <span class="dconn-wb-leg-item" data-leg="eval-node"><i class="dot dot-delivered"></i>Delivered leaf</span>
    <span class="dconn-wb-leg-item" data-leg="eval-node"><i class="dot dot-unreached"></i>Unreached (slate)</span>
    <span class="dconn-wb-leg-item"><i class="dot dot-selected"></i>Selected (amber)</span>
    <span class="dconn-wb-leg-sep">|</span>
    <span class="dconn-wb-leg-item" data-leg="obs-edge"><i class="dot dot-obs-inf"></i>Observer-inferred</span>
    <span class="dconn-wb-leg-item" data-leg="truth-edge"><i class="dot dot-truth"></i>Ground-truth (eval)</span>
    <span class="dconn-wb-leg-item" data-leg="overlay-edge"><i class="dot dot-tp"></i>TP (teal)</span>
    <span class="dconn-wb-leg-item" data-leg="overlay-edge"><i class="dot dot-fp"></i>FP (red)</span>
    <span class="dconn-wb-leg-item" data-leg="overlay-edge"><i class="dot dot-fn"></i>FN (dashed)</span>
    <span class="dconn-wb-leg-meta" id="canvas-meta">Recorded trace replay (presentation animation != physical BLE latency)</span>
  </div>

  <div class="dconn-wb-resizer" id="stage-resizer" title="Drag vertically to resize Canvas and Event Console (double-click to reset)" role="separator" aria-orientation="horizontal">
    <span class="dconn-wb-resizer-grip"></span>
  </div>

  <div class="dconn-wb-event-dock" id="event-dock">
    <div class="dconn-wb-dock-bar">
      <div class="dconn-wb-dock-left">
        <span class="dconn-wb-dock-title" id="dock-title">EVENT CONSOLE (OBSERVER-VISIBLE)</span>
        <span class="dconn-wb-dock-count" id="ev-match-count">0/0</span>
      </div>
      <div class="dconn-wb-dock-filters">
        <input type="text" id="ev-search" class="dconn-wb-ev-search" placeholder="Filter sender / ID..." aria-label="Search event console by sender identity" />
        <select id="ev-ttl" class="dconn-wb-select" aria-label="Filter event console by TTL">
          <option value="all">TTL: All</option>
        </select>
        <div class="dconn-wb-status-pills" role="group" aria-label="Filter by event status">
          <button type="button" class="dconn-wb-pill-btn is-active" data-ev-status="all">All</button>
          <button type="button" class="dconn-wb-pill-btn" data-ev-status="active">Active</button>
          <button type="button" class="dconn-wb-pill-btn" data-ev-status="done">Done</button>
          <button type="button" class="dconn-wb-pill-btn" data-ev-status="pending">Wait</button>
        </div>
      </div>
    </div>
    <div class="dconn-wb-event-scroll" id="event-scroll">
      <table class="dconn-wb-event-table">
        <thead id="event-thead"></thead>
        <tbody id="event-tbody"></tbody>
      </table>
    </div>
  </div>
</div>
"""

_MESH_CANVAS_CSS = """
.dconn-wb-canvas-shell {
    background: #12151C;
    border: 1px solid #242936;
    border-radius: 2px;
    padding: 6px 8px;
    color: #DCE1EA;
    font-family: 'IBM Plex Sans', -apple-system, BlinkMacSystemFont, sans-serif;
    user-select: none;
}

.dconn-wb-topbar {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 6px;
    margin-bottom: 5px;
}

.dconn-wb-title-wrap {
    display: flex;
    align-items: center;
    gap: 6px;
    flex-wrap: wrap;
}

.dconn-wb-badge {
    font-family: 'IBM Plex Mono', monospace;
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 0.05em;
    color: #D49B4B;
    background: rgba(212, 155, 75, 0.12);
    border: 1px solid rgba(212, 155, 75, 0.35);
    padding: 1px 5px;
    border-radius: 2px;
    text-transform: uppercase;
}

.dconn-wb-canvas-title {
    font-family: 'IBM Plex Mono', monospace;
    font-size: 11.5px;
    font-weight: 600;
    color: #DCE1EA;
}

.dconn-wb-scope-tag {
    font-family: 'IBM Plex Mono', monospace;
    font-size: 10px;
    padding: 1px 5px;
    border-radius: 2px;
    border: 1px solid rgba(212, 155, 75, 0.40);
    background: #0D0F14;
    color: #D49B4B;
}

.dconn-wb-scope-tag.is-observer {
    color: #6FA6E0;
    border-color: rgba(74, 128, 184, 0.45);
}

.dconn-wb-mode-group,
.dconn-wb-transport,
.dconn-wb-view-tools {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 4px;
}

.dconn-wb-toolbar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    background: #0E1117;
    border: 1px solid #242936;
    border-radius: 2px;
    padding: 4px 7px;
    margin-bottom: 5px;
}

.dconn-wb-btn {
    background: #181C24;
    color: #C7D0DF;
    border: 1px solid #2E3545;
    border-radius: 2px;
    padding: 2px 7px;
    font-family: 'IBM Plex Mono', monospace;
    font-size: 10.5px;
    font-weight: 500;
    cursor: pointer;
    transition: background 100ms ease, border-color 100ms ease, color 100ms ease;
}

.dconn-wb-btn:hover:not(:disabled) {
    background: #202634;
    border-color: #4A80B8;
    color: #FFFFFF;
}

.dconn-wb-btn:focus-visible {
    outline: 1.5px solid #4A80B8;
    outline-offset: 1px;
}

.dconn-wb-btn:disabled {
    opacity: 0.55;
    cursor: default;
}

.dconn-wb-btn--primary {
    background: rgba(74, 128, 184, 0.18);
    border-color: rgba(74, 128, 184, 0.55);
    color: #B4D3F5;
}

.dconn-wb-btn--primary.is-active {
    background: #4A80B8;
    border-color: #4A80B8;
    color: #090C11;
    font-weight: 600;
}

.dconn-wb-btn.is-paused-active {
    border-color: #D49B4B;
    color: #D49B4B;
}

.dconn-wb-inline-label {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font-family: 'IBM Plex Mono', monospace;
    font-size: 10.5px;
    color: #8A93A4;
    margin-left: 2px;
}

.dconn-wb-select {
    background: #181C24;
    color: #DCE1EA;
    border: 1px solid #2E3545;
    border-radius: 2px;
    padding: 2px 5px;
    font-family: 'IBM Plex Mono', monospace;
    font-size: 10.5px;
}

.dconn-wb-timeline-wrap {
    display: flex;
    flex-direction: column;
    gap: 2px;
    flex: 1 1 220px;
    min-width: 190px;
}

.dconn-wb-timeline-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
}

.dconn-wb-clock {
    font-family: 'IBM Plex Mono', monospace;
    font-variant-numeric: tabular-nums;
    font-size: 11px;
    color: #DCE1EA;
    font-weight: 600;
}

.dconn-wb-tx-states {
    font-family: 'IBM Plex Mono', monospace;
    font-variant-numeric: tabular-nums;
    font-size: 10px;
    color: #8A93A4;
}

.dconn-wb-ruler-box {
    position: relative;
    height: 15px;
    display: flex;
    align-items: center;
}

.dconn-wb-ticks {
    position: absolute;
    left: 6px;
    right: 6px;
    top: 2px;
    bottom: 2px;
    pointer-events: none;
}

.dconn-wb-tick {
    position: absolute;
    width: 2px;
    top: 1px;
    bottom: 1px;
    background: #2F3646;
    transform: translateX(-1px);
}

.dconn-wb-tick.is-done { background: #5C6678; }
.dconn-wb-tick.is-active { background: #D49B4B; width: 3px; top: 0; bottom: 0; }

.dconn-wb-slider {
    position: relative;
    z-index: 2;
    width: 100%;
    accent-color: #4A80B8;
    cursor: pointer;
    height: 4px;
    margin: 0;
    background: transparent;
}

.dconn-wb-stage {
    position: relative;
    width: 100%;
    height: 420px;
    background: #090B0F;
    border: 1px solid #242936;
    border-radius: 2px;
    overflow: hidden;
    cursor: grab;
}

.dconn-wb-stage.is-dragging {
    cursor: grabbing;
}

#dconn-canvas {
    width: 100%;
    height: 100%;
    display: block;
}

.dconn-wb-hud-left,
.dconn-wb-hud-right {
    position: absolute;
    bottom: 6px;
    font-family: 'IBM Plex Mono', monospace;
    font-variant-numeric: tabular-nums;
    font-size: 10px;
    color: #7D8799;
    background: rgba(13, 15, 20, 0.90);
    border: 1px solid #242936;
    border-radius: 2px;
    padding: 1px 6px;
    pointer-events: none;
}

.dconn-wb-hud-left { left: 6px; }
.dconn-wb-hud-right { right: 6px; }

.dconn-wb-tooltip {
    position: absolute;
    pointer-events: none;
    background: #14171E;
    border: 1px solid #363E50;
    border-radius: 2px;
    padding: 5px 8px;
    font-size: 11px;
    line-height: 1.4;
    color: #DCE1EA;
    z-index: 10;
    max-width: 260px;
}

.dconn-wb-legend {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 5px 10px;
    margin-top: 5px;
    font-family: 'IBM Plex Mono', monospace;
    font-size: 10px;
    color: #8A93A4;
}

.dconn-wb-leg-item {
    display: inline-flex;
    align-items: center;
    gap: 4px;
}

.dconn-wb-leg-item[hidden] {
    display: none;
}

.dconn-wb-leg-sep {
    color: #2E3545;
}

.dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    display: inline-block;
}

.dot-source { background: #2E9E8B; border: 1px solid #78F0DF; }
.dot-relay { background: #4A80B8; border: 1.5px solid #96C2EE; box-sizing: border-box; }
.dot-delivered { background: #3A6694; }
.dot-active-tx { background: #6088B4; border: 1.5px solid #6FA6E0; }
.dot-steel { background: #7C8699; }
.dot-unreached { background: #3B414D; }
.dot-selected { background: transparent; border: 2px solid #D49B4B; }
.dot-truth { background: #5C6678; border-radius: 1px; height: 2px; width: 12px; }
.dot-obs-inf { background: #4A80B8; border-radius: 1px; height: 3px; width: 12px; }
.dot-tp { background: #2E9E8B; border-radius: 1px; height: 3px; width: 12px; }
.dot-fp { background: repeating-linear-gradient(90deg, #D15B5B 0 4px, transparent 4px 7px); border-radius: 1px; height: 3px; width: 12px; }
.dot-fn { background: repeating-linear-gradient(90deg, #5C6678 0 3px, transparent 3px 6px); border-radius: 1px; height: 2px; width: 12px; }

.dconn-wb-leg-meta {
    margin-left: auto;
    font-size: 9.5px;
    color: #727C8F;
}

/* Interactive Drag Splitter between Canvas and Event Console */
.dconn-wb-resizer {
    margin-top: 5px;
    height: 7px;
    background: #161A22;
    border-top: 1px solid #242936;
    border-bottom: 1px solid #242936;
    cursor: row-resize;
    display: flex;
    align-items: center;
    justify-content: center;
}

.dconn-wb-resizer[hidden] {
    display: none;
}

.dconn-wb-resizer:hover,
.dconn-wb-resizer.is-resizing {
    background: #1E2838;
    border-color: #4A80B8;
}

.dconn-wb-resizer-grip {
    width: 34px;
    height: 2px;
    border-radius: 1px;
    background: #4C566A;
}

/* Synchronized Wireshark-style Event Console */
.dconn-wb-event-dock {
    background: #0E1117;
    border: 1px solid #242936;
    border-top: none;
    border-radius: 0 0 2px 2px;
}

.dconn-wb-event-dock[hidden] {
    display: none;
}

.dconn-wb-dock-bar {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 6px;
    padding: 4px 7px;
    background: #161A22;
    border-bottom: 1px solid #242936;
}

.dconn-wb-dock-left,
.dconn-wb-dock-filters {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
}

.dconn-wb-dock-title {
    font-family: 'IBM Plex Mono', monospace;
    font-size: 10.5px;
    font-weight: 600;
    color: #DCE1EA;
    text-transform: uppercase;
    letter-spacing: 0.04em;
}

.dconn-wb-dock-count {
    font-family: 'IBM Plex Mono', monospace;
    font-variant-numeric: tabular-nums;
    font-size: 10px;
    color: #6FA6E0;
    background: #0E1117;
    border: 1px solid #242936;
    padding: 0 5px;
    border-radius: 2px;
}

.dconn-wb-ev-search {
    background: #0E1117;
    color: #DCE1EA;
    border: 1px solid #2E3545;
    border-radius: 2px;
    padding: 2px 6px;
    font-family: 'IBM Plex Mono', monospace;
    font-size: 10.5px;
    width: 155px;
    user-select: text;
}

.dconn-wb-ev-search:focus {
    outline: 1px solid #4A80B8;
    border-color: #4A80B8;
}

.dconn-wb-status-pills {
    display: inline-flex;
    border: 1px solid #2E3545;
    border-radius: 2px;
    overflow: hidden;
}

.dconn-wb-pill-btn {
    background: #12151C;
    color: #8A93A4;
    border: none;
    border-right: 1px solid #242936;
    padding: 2px 6px;
    font-family: 'IBM Plex Mono', monospace;
    font-size: 10px;
    cursor: pointer;
}

.dconn-wb-pill-btn:last-child {
    border-right: none;
}

.dconn-wb-pill-btn.is-active {
    background: #1D2D42;
    color: #DCE1EA;
    font-weight: 600;
}

.dconn-wb-event-scroll {
    height: 165px;
    overflow-y: auto;
}

.dconn-wb-event-table {
    width: 100%;
    border-collapse: collapse;
    font-family: 'IBM Plex Mono', monospace;
    font-variant-numeric: tabular-nums;
    font-size: 10.5px;
}

.dconn-wb-event-table th {
    position: sticky;
    top: 0;
    background: #14171E;
    color: #8A93A4;
    text-align: left;
    padding: 3px 7px;
    border-bottom: 1px solid #242936;
    font-weight: 600;
    font-size: 10px;
    text-transform: uppercase;
}

.dconn-wb-event-table td {
    padding: 2.5px 7px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.03);
    cursor: pointer;
}

.dconn-wb-event-row.state-done { color: #6B7485; }
.dconn-wb-event-row.state-active {
    background: #192A3E;
    color: #E6ECF5;
    border-left: 2px solid #D49B4B;
}
.dconn-wb-event-row.state-pending { color: #8A93A4; }
.dconn-wb-event-row:hover { background: #1B212C; }

.ev-pill {
    display: inline-block;
    padding: 0 5px;
    border-radius: 2px;
    font-size: 9.5px;
    font-weight: 600;
}

.ev-pill-done { color: #7C8699; border: 1px solid #2F3646; }
.ev-pill-active { color: #D49B4B; border: 1px solid rgba(212, 155, 75, 0.55); background: rgba(212, 155, 75, 0.14); }
.ev-pill-wait { color: #6B7485; border: 1px solid #242936; }
"""

_MESH_CANVAS_JS = """
const _ST = new WeakMap();

export default function (component) {
  const { data, parentElement, setStateValue } = component;
  if (!data || !parentElement) return;

  const prev = _ST.get(parentElement);
  if (prev && prev.cleanup) {
    prev.cleanup();
  }

  const canvas = parentElement.querySelector("#dconn-canvas");
  const stage = parentElement.querySelector("#canvas-stage");
  const resizer = parentElement.querySelector("#stage-resizer");
  const tooltip = parentElement.querySelector("#canvas-tooltip");
  const titleEl = parentElement.querySelector("#canvas-title");
  const badgeEl = parentElement.querySelector("#canvas-badge");
  const scopeTagEl = parentElement.querySelector("#canvas-scope-tag");
  const metaEl = parentElement.querySelector("#canvas-meta");
  const hudProjEl = parentElement.querySelector("#hud-proj-note");
  const hudZoomEl = parentElement.querySelector("#hud-zoom");
  const simClockEl = parentElement.querySelector("#sim-clock");
  const txStatesEl = parentElement.querySelector("#tx-states");
  const ticksEl = parentElement.querySelector("#timeline-ticks");
  const eventDock = parentElement.querySelector("#event-dock");
  const dockTitleEl = parentElement.querySelector("#dock-title");
  const evCountEl = parentElement.querySelector("#ev-match-count");
  const evSearchEl = parentElement.querySelector("#ev-search");
  const evTtlEl = parentElement.querySelector("#ev-ttl");
  const eventScroll = parentElement.querySelector("#event-scroll");
  const eventThead = parentElement.querySelector("#event-thead");
  const eventTbody = parentElement.querySelector("#event-tbody");

  const modeBtn = parentElement.querySelector("#btn-mode");
  const projBtn = parentElement.querySelector("#btn-proj");
  const labelsBtn = parentElement.querySelector("#btn-labels");
  const dockBtn = parentElement.querySelector("#btn-dock");
  const runBtn = parentElement.querySelector("#btn-run");
  const pauseBtn = parentElement.querySelector("#btn-pause");
  const stepBtn = parentElement.querySelector("#btn-step");
  const resetBtn = parentElement.querySelector("#btn-reset");
  const speedSel = parentElement.querySelector("#sel-speed");
  const scrubber = parentElement.querySelector("#time-scrubber");
  const pktBtn = parentElement.querySelector("#btn-pkt");
  const zoomOutBtn = parentElement.querySelector("#btn-zoom-out");
  const zoomInBtn = parentElement.querySelector("#btn-zoom-in");
  const zoomResetBtn = parentElement.querySelector("#btn-zoom-reset");
  const statusPillBtns = parentElement.querySelectorAll(".dconn-wb-pill-btn[data-ev-status]");

  if (!canvas || !stage) return;
  const ctx = canvas.getContext("2d");

  if (titleEl) titleEl.textContent = data.title || "Mesh topology";
  if (badgeEl) badgeEl.textContent = data.badge || "TRACE REPLAY";

  const nodes = Array.isArray(data.nodes) ? data.nodes : [];
  const gtEdges = Array.isArray(data.ground_truth_edges) ? data.ground_truth_edges : [];
  const infEdges = Array.isArray(data.inferred_edges) ? data.inferred_edges : [];
  const txs = Array.isArray(data.transmissions) ? data.transmissions : [];
  const forcedMode = data.force_view_mode || null;
  const allowDock = Boolean(data.show_event_dock);
  const defaultStageH = Number(data.height) || 420;
  const defaultDockH = Number(data.event_dock_height) || 155;

  const persisted = (prev && prev.persisted) ? prev.persisted : {
    viewMode: forcedMode || data.initial_view_mode || "observer",
    isoMode: true,
    labelMode: "id",
    showPackets: true,
    showDock: allowDock,
    lastPropShowDock: allowDock,
    stageHeight: defaultStageH,
    dockHeight: defaultDockH,
    evSearch: "",
    evTtl: "all",
    evStatus: "all",
    zoom: 1.0,
    panX: 0,
    panY: 0,
    selectedNodeId: (data.selected_node_id !== undefined && data.selected_node_id !== null)
      ? Number(data.selected_node_id)
      : 0,
    selectedEdgeKey: null,
    speed: 1.0,
    playing: true,
    simTime: 0.0,
    runSignature: "",
    clickSeq: 0,
  };

  const runSig = `${data.scenario}|${data.node_count}|${data.seed}|${data.epoch}|${txs.length}`;
  if (persisted.runSignature !== runSig) {
    persisted.simTime = 0.0;
    persisted.playing = true;
    persisted.evTtl = "all";
    persisted.selectedEdgeKey = null;
    persisted.runSignature = runSig;
  }
  if (forcedMode) {
    persisted.viewMode = forcedMode;
  }
  if (data.selected_node_id !== undefined && data.selected_node_id !== null) {
    persisted.selectedNodeId = Number(data.selected_node_id);
  }
  if (data.selection_kind === "edge" && Array.isArray(data.selected_edge) && data.selected_edge.length === 2) {
    const eu = Math.min(Number(data.selected_edge[0]), Number(data.selected_edge[1]));
    const ev = Math.max(Number(data.selected_edge[0]), Number(data.selected_edge[1]));
    persisted.selectedEdgeKey = `${eu}-${ev}`;
  } else if (data.selection_kind === "node") {
    persisted.selectedEdgeKey = null;
  }
  if (persisted.lastPropShowDock !== allowDock) {
    persisted.showDock = allowDock;
    persisted.lastPropShowDock = allowDock;
  }
  if (!allowDock) {
    persisted.showDock = false;
  }

  stage.style.height = `${persisted.stageHeight}px`;
  if (eventScroll) {
    eventScroll.style.height = `${persisted.dockHeight}px`;
  }
  if (evSearchEl) evSearchEl.value = persisted.evSearch || "";

  // Gentle deterministic declustering over normalized 2D coords
  const layoutNodes = nodes.map((n) => ({
    id: Number(n.id),
    nx: Number(n.x),
    ny: Number(n.y),
  }));
  if (layoutNodes.length > 1) {
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    layoutNodes.forEach((p) => {
      if (p.nx < minX) minX = p.nx;
      if (p.nx > maxX) maxX = p.nx;
      if (p.ny < minY) minY = p.ny;
      if (p.ny > maxY) maxY = p.ny;
    });
    const spanX = Math.max(0.08, maxX - minX);
    const spanY = Math.max(0.08, maxY - minY);
    layoutNodes.forEach((p) => {
      p.nx = 0.08 + ((p.nx - minX) / spanX) * 0.84;
      p.ny = 0.08 + ((p.ny - minY) / spanY) * 0.84;
    });
    const minDist = Math.min(0.16, 0.72 / Math.sqrt(layoutNodes.length));
    for (let iter = 0; iter < 28; iter += 1) {
      for (let i = 0; i < layoutNodes.length; i += 1) {
        for (let j = i + 1; j < layoutNodes.length; j += 1) {
          const a = layoutNodes[i];
          const b = layoutNodes[j];
          let dx = b.nx - a.nx;
          let dy = b.ny - a.ny;
          let dist = Math.hypot(dx, dy);
          if (dist < 1e-4) {
            dx = 0.01 * ((i % 3) - 1 || 1);
            dy = 0.01 * ((j % 3) - 1 || -1);
            dist = Math.hypot(dx, dy);
          }
          if (dist < minDist) {
            const push = (minDist - dist) * 0.28;
            const ux = dx / dist;
            const uy = dy / dist;
            a.nx = Math.min(0.95, Math.max(0.05, a.nx - ux * push));
            a.ny = Math.min(0.95, Math.max(0.05, a.ny - uy * push));
            b.nx = Math.min(0.95, Math.max(0.05, b.nx + ux * push));
            b.ny = Math.min(0.95, Math.max(0.05, b.ny + uy * push));
          }
        }
      }
    }
  }
  const layoutPosMap = new Map();
  layoutNodes.forEach((p) => layoutPosMap.set(p.id, p));

  const nodeMap = new Map();
  nodes.forEach((n) => nodeMap.set(Number(n.id), n));

  const gtEdgeSet = new Set(
    gtEdges.map((e) => {
      const a = Math.min(Number(e[0]), Number(e[1]));
      const b = Math.max(Number(e[0]), Number(e[1]));
      return `${a}-${b}`;
    })
  );
  const infEdgeSet = new Set(
    infEdges.map((e) => {
      const a = Math.min(Number(e[0]), Number(e[1]));
      const b = Math.max(Number(e[0]), Number(e[1]));
      return `${a}-${b}`;
    })
  );
  const allEvalEdges = [];
  const seenEvalEdges = new Set();
  gtEdges.concat(infEdges).forEach((e) => {
    const u = Math.min(Number(e[0]), Number(e[1]));
    const v = Math.max(Number(e[0]), Number(e[1]));
    const ek = `${u}-${v}`;
    if (!seenEvalEdges.has(ek)) {
      seenEvalEdges.add(ek);
      allEvalEdges.push([u, v, ek]);
    }
  });

  // Sort transmissions strictly by (time, original index)
  const orderedTxs = txs
    .map((t, i) => ({ ...t, _origIdx: i }))
    .sort((a, b) => (Number(a.time) - Number(b.time)) || (a._origIdx - b._origIdx));

  let maxTxTime = 0;
  const distinctTimes = [];
  const seenTimes = new Set();
  const ttlValues = new Set();
  orderedTxs.forEach((t) => {
    const tm = Number(t.time) || 0;
    if (tm > maxTxTime) maxTxTime = tm;
    const key = tm.toFixed(6);
    if (!seenTimes.has(key)) {
      seenTimes.add(key);
      distinctTimes.push(tm);
    }
    ttlValues.add(Number(t.ttl));
  });
  distinctTimes.sort((a, b) => a - b);

  const traceItems = orderedTxs.map((t, idx) => {
    const start = Number(t.time) || 0;
    const hasRecv = t.receiver !== undefined && t.receiver !== null;
    const recvId = hasRecv ? Number(t.receiver) : null;
    const recvNode = recvId !== null ? nodeMap.get(recvId) : null;
    const recvDeliv = recvNode && recvNode.delivery_time !== null && recvNode.delivery_time !== undefined
      ? Number(recvNode.delivery_time)
      : null;
    let end = start + 0.85;
    if (recvDeliv !== null && recvDeliv > start + 0.05) {
      end = Math.min(recvDeliv, start + 1.45);
    }
    return {
      idx: idx + 1,
      sender: Number(t.sender),
      receiver: recvId,
      ttl: Number(t.ttl),
      time: start,
      endTime: end,
      sender_visible: String(t.sender_visible || t.sender),
    };
  });

  const timelineMax = Math.max(maxTxTime + 1.0, 1.0);
  if (persisted.simTime > timelineMax) persisted.simTime = 0.0;

  let hoverNodeId = null;
  let hoverEdgeKey = null;
  let draggingCanvas = false;
  let dragMoved = false;
  let dragStartX = 0;
  let dragStartY = 0;
  let dragPanStartX = 0;
  let dragPanStartY = 0;
  let resizingSplit = false;
  let resizeStartY = 0;
  let resizeStartStageH = persisted.stageHeight;
  let resizeStartDockH = persisted.dockHeight;
  let lastScreenNodes = [];
  let lastScreenEdges = [];
  let rafId = null;
  let lastFrameMs = performance.now();
  let lastDockSig = "";

  if (speedSel) speedSel.value = String(persisted.speed);

  function populateTtlFilter() {
    if (!evTtlEl) return;
    const sortedTtls = Array.from(ttlValues).sort((a, b) => b - a);
    evTtlEl.innerHTML = '<option value="all">TTL: All</option>' + sortedTtls.map((v) => `<option value="${v}">TTL: ${v}</option>`).join("");
    if (persisted.evTtl !== "all" && sortedTtls.includes(Number(persisted.evTtl))) {
      evTtlEl.value = String(persisted.evTtl);
    } else {
      persisted.evTtl = "all";
      evTtlEl.value = "all";
    }
  }

  function buildTimelineTicks() {
    if (!ticksEl) return;
    ticksEl.innerHTML = "";
    distinctTimes.forEach((tm) => {
      const el = document.createElement("span");
      el.className = "dconn-wb-tick";
      el.dataset.time = String(tm);
      const pct = Math.min(100, Math.max(0, (tm / timelineMax) * 100));
      el.style.left = `${pct.toFixed(2)}%`;
      ticksEl.appendChild(el);
    });
  }

  function updateTimelineTicks() {
    if (!ticksEl) return;
    const children = ticksEl.children;
    for (let i = 0; i < children.length; i += 1) {
      const el = children[i];
      const tm = Number(el.dataset.time || 0);
      const isActive = Math.abs(persisted.simTime - tm) <= 0.45 && persisted.simTime >= tm - 0.05;
      const isDone = persisted.simTime > tm + 0.45;
      el.classList.toggle("is-active", isActive);
      el.classList.toggle("is-done", isDone);
    }
  }

  function buildEventDockHeader() {
    if (!eventThead) return;
    if (persisted.viewMode === "observer") {
      if (dockTitleEl) dockTitleEl.textContent = "EVENT CONSOLE (OBSERVER-VISIBLE)";
      eventThead.innerHTML = "<tr><th>Event#</th><th>Sim Time</th><th>Visible Sender</th><th>TTL</th><th>Receiver</th><th>Status</th></tr>";
    } else {
      if (dockTitleEl) dockTitleEl.textContent = "EVENT CONSOLE (EVALUATOR TRACE)";
      eventThead.innerHTML = "<tr><th>Event#</th><th>Sim Time</th><th>Hop (Src -> Dst)</th><th>Visible Sender</th><th>TTL</th><th>Status</th></tr>";
    }
  }

  function syncStatusPills() {
    statusPillBtns.forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.evStatus === persisted.evStatus);
    });
  }

  function syncEventDock(forceRebuild) {
    if (!eventDock) return;
    eventDock.hidden = !persisted.showDock;
    if (resizer) resizer.hidden = !persisted.showDock;
    if (!persisted.showDock || !eventTbody) return;

    const states = traceItems.map((tx) => {
      if (persisted.simTime >= tx.time - 1e-6 && persisted.simTime <= tx.endTime + 1e-6) return "active";
      if (persisted.simTime > tx.endTime + 1e-6) return "done";
      return "pending";
    });
    const q = (persisted.evSearch || "").trim().toLowerCase();
    const ttlF = persisted.evTtl;
    const stF = persisted.evStatus;

    const sig = `${persisted.viewMode}|${q}|${ttlF}|${stF}|${states.join("")}`;
    if (!forceRebuild && sig === lastDockSig) return;
    lastDockSig = sig;

    const isObs = persisted.viewMode === "observer";
    let htmlRows = "";
    let matchCount = 0;
    let firstActiveRowPos = -1;

    for (let i = 0; i < traceItems.length; i += 1) {
      const tx = traceItems[i];
      const st = states[i];

      if (stF !== "all" && st !== stF) continue;
      if (ttlF !== "all" && String(tx.ttl) !== String(ttlF)) continue;
      if (q) {
        const hay = isObs
          ? `${tx.sender_visible} #${tx.idx}`.toLowerCase()
          : `${tx.sender_visible} node-${tx.sender} node-${tx.receiver} #${tx.idx}`.toLowerCase();
        if (!hay.includes(q)) continue;
      }

      if (st === "active" && firstActiveRowPos < 0) firstActiveRowPos = matchCount;
      matchCount += 1;

      const pill = st === "active"
        ? '<span class="ev-pill ev-pill-active">ACTIVE</span>'
        : st === "done"
        ? '<span class="ev-pill ev-pill-done">DONE</span>'
        : '<span class="ev-pill ev-pill-wait">WAIT</span>';
      const rowCls = `dconn-wb-event-row state-${st}`;
      const visShort = tx.sender_visible.length > 14 ? `${tx.sender_visible.slice(0, 14)}..` : tx.sender_visible;
      if (isObs) {
        htmlRows += `<tr class="${rowCls}" data-ev-idx="${i}"><td>#${tx.idx}</td><td>${tx.time.toFixed(4)}u</td><td>${visShort}</td><td>${tx.ttl}</td><td style="color:#6B7485;">Hidden</td><td>${pill}</td></tr>`;
      } else {
        const recvLabel = tx.receiver !== null ? `node-${tx.receiver}` : "?";
        htmlRows += `<tr class="${rowCls}" data-ev-idx="${i}"><td>#${tx.idx}</td><td>${tx.time.toFixed(4)}u</td><td>node-${tx.sender} -> ${recvLabel}</td><td>${visShort}</td><td>${tx.ttl}</td><td>${pill}</td></tr>`;
      }
    }

    if (matchCount === 0) {
      htmlRows = '<tr><td colspan="6" style="color:#7D8799;padding:8px;text-align:center;">No trace events match current filters.</td></tr>';
    }
    eventTbody.innerHTML = htmlRows;
    if (evCountEl) evCountEl.textContent = `${matchCount}/${traceItems.length}`;

    if (persisted.playing && firstActiveRowPos >= 0 && eventScroll) {
      const rowEl = eventTbody.children[firstActiveRowPos];
      if (rowEl) {
        const rowTop = rowEl.offsetTop;
        const rowBot = rowTop + rowEl.offsetHeight;
        if (rowTop < eventScroll.scrollTop || rowBot > eventScroll.scrollTop + eventScroll.clientHeight) {
          eventScroll.scrollTop = Math.max(0, rowTop - 26);
        }
      }
    }
  }

  function syncToolbar() {
    if (modeBtn) {
      if (forcedMode) {
        modeBtn.style.display = "none";
      } else {
        modeBtn.style.display = "inline-block";
        if (persisted.viewMode === "observer") modeBtn.textContent = "View: Observer (Public)";
        else if (persisted.viewMode === "overlay") modeBtn.textContent = "View: Compare Overlay";
        else modeBtn.textContent = "View: Ground Truth";
      }
    }
    const legItems = parentElement.querySelectorAll(".dconn-wb-leg-item[data-leg]");
    legItems.forEach((item) => {
      const cat = item.dataset.leg;
      if (persisted.viewMode === "observer") {
        item.hidden = !(cat === "obs-node" || cat === "obs-edge");
      } else if (persisted.viewMode === "ground_truth") {
        item.hidden = !(cat === "eval-node" || cat === "truth-edge");
      } else {
        item.hidden = !(cat === "eval-node" || cat === "overlay-edge");
      }
    });
    if (scopeTagEl) {
      if (persisted.viewMode === "observer") {
        scopeTagEl.textContent = "Observer (Public only)";
        scopeTagEl.classList.add("is-observer");
      } else if (persisted.viewMode === "overlay") {
        scopeTagEl.textContent = "Evaluator: Compare Overlay";
        scopeTagEl.classList.remove("is-observer");
      } else {
        scopeTagEl.textContent = "Evaluator: Ground Truth";
        scopeTagEl.classList.remove("is-observer");
      }
    }
    if (projBtn) projBtn.textContent = persisted.isoMode ? "Proj: 2.5D Iso" : "Proj: 2D Planar";
    if (hudProjEl) hudProjEl.textContent = persisted.isoMode ? "2.5D Iso view of 2D topology coords" : "2D Planar topology coords";
    if (labelsBtn) {
      labelsBtn.textContent = persisted.labelMode === "id" ? "Labels: Node ID" : persisted.labelMode === "visible" ? "Labels: Visible ID" : "Labels: Off";
    }
    if (dockBtn) {
      dockBtn.style.display = allowDock ? "inline-block" : "none";
      dockBtn.textContent = persisted.showDock ? "Log: On" : "Log: Off";
    }
    if (pktBtn) pktBtn.textContent = persisted.showPackets ? "Pkt: On" : "Pkt: Off";
    if (runBtn && pauseBtn) {
      runBtn.classList.toggle("is-active", persisted.playing);
      pauseBtn.classList.toggle("is-paused-active", !persisted.playing);
    }
    if (hudZoomEl) hudZoomEl.textContent = `Zoom: ${persisted.zoom.toFixed(2)}x`;
    if (simClockEl) simClockEl.textContent = `Sim Time: ${persisted.simTime.toFixed(4)} u`;
    if (scrubber) {
      const ratio = timelineMax > 0 ? Math.min(1, Math.max(0, persisted.simTime / timelineMax)) : 0;
      scrubber.value = String(Math.round(ratio * 1000));
    }

    let doneCount = 0;
    let activeCount = 0;
    let pendingCount = 0;
    for (let i = 0; i < traceItems.length; i += 1) {
      const tx = traceItems[i];
      if (persisted.simTime >= tx.time - 1e-6 && persisted.simTime <= tx.endTime + 1e-6) activeCount += 1;
      else if (persisted.simTime > tx.endTime + 1e-6) doneCount += 1;
      else pendingCount += 1;
    }
    if (txStatesEl) {
      txStatesEl.textContent = `Done: ${doneCount} · Active: ${activeCount} · Pending: ${pendingCount}`;
    }
    if (metaEl) {
      metaEl.textContent = persisted.viewMode === "observer"
        ? `Public broadcast pulses only (receiver hops hidden) · ${infEdges.length} inferred edges`
        : `${gtEdges.length} truth edges · ${infEdges.length} inferred · replay animation != radio latency`;
    }
    updateTimelineTicks();
    syncEventDock(false);
  }

  function resize() {
    const rect = canvas.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.max(1, Math.floor(rect.width * dpr));
    canvas.height = Math.max(1, Math.floor(rect.height * dpr));
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  function projectCoord(xNorm, yNorm, degree, w, h) {
    const span = Math.min(w * 0.92, h * 0.88) * persisted.zoom;
    const cx = w * 0.5 + persisted.panX;
    const cy = h * 0.52 + persisted.panY;
    const dx = xNorm - 0.5;
    const dy = yNorm - 0.5;

    if (!persisted.isoMode) {
      const sx = cx + dx * span;
      const sy = cy + dy * span;
      return { gx: sx, gy: sy, sx, sy, depth: yNorm };
    }

    const angle = 0.54;
    const cosA = Math.cos(angle);
    const sinA = Math.sin(angle);
    const rx = dx * cosA - dy * sinA;
    const ry = dx * sinA + dy * cosA;
    const gx = cx + rx * span * 1.04;
    const gy = cy + ry * span * 0.62;
    const lift = 10 + Math.min(12, Number(degree || 2) * 1.3);
    const sy = gy - lift * Math.max(0.75, Math.min(1.4, persisted.zoom));
    return { gx, gy, sx: gx, sy, depth: ry };
  }

  function drawBackgroundGrid(w, h) {
    ctx.save();
    if (!persisted.isoMode) {
      ctx.strokeStyle = "rgba(255, 255, 255, 0.03)";
      ctx.lineWidth = 1;
      const step = 36;
      for (let x = (w * 0.5 + persisted.panX) % step; x < w; x += step) {
        ctx.beginPath();
        ctx.moveTo(x, 0);
        ctx.lineTo(x, h);
        ctx.stroke();
      }
      for (let y = (h * 0.52 + persisted.panY) % step; y < h; y += step) {
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(w, y);
        ctx.stroke();
      }
    } else {
      ctx.strokeStyle = "rgba(138, 147, 164, 0.08)";
      ctx.lineWidth = 1;
      const divisions = 6;
      for (let i = 0; i <= divisions; i += 1) {
        const t = i / divisions;
        const p0 = projectCoord(t, 0, 2, w, h);
        const p1 = projectCoord(t, 1, 2, w, h);
        ctx.beginPath();
        ctx.moveTo(p0.gx, p0.gy);
        ctx.lineTo(p1.gx, p1.gy);
        ctx.stroke();

        const q0 = projectCoord(0, t, 2, w, h);
        const q1 = projectCoord(1, t, 2, w, h);
        ctx.beginPath();
        ctx.moveTo(q0.gx, q0.gy);
        ctx.lineTo(q1.gx, q1.gy);
        ctx.stroke();
      }
      const c00 = projectCoord(0, 0, 2, w, h);
      const c10 = projectCoord(1, 0, 2, w, h);
      const c11 = projectCoord(1, 1, 2, w, h);
      const c01 = projectCoord(0, 1, 2, w, h);
      ctx.strokeStyle = "rgba(74, 128, 184, 0.20)";
      ctx.beginPath();
      ctx.moveTo(c00.gx, c00.gy);
      ctx.lineTo(c10.gx, c10.gy);
      ctx.lineTo(c11.gx, c11.gy);
      ctx.lineTo(c01.gx, c01.gy);
      ctx.closePath();
      ctx.stroke();
    }
    ctx.restore();
  }

  function drawSphereNode(pt, n, isSelected, isHovered, isActiveSender) {
    const isObserver = persisted.viewMode === "observer";
    const isSource = !isObserver && Number(n.id) === 0;
    const delivTime = n.delivery_time !== null && n.delivery_time !== undefined ? Number(n.delivery_time) : null;
    const isReachedNow = !isObserver && Boolean(n.delivered) && (delivTime === null || persisted.simTime >= delivTime - 1e-6);
    const isRelay = !isObserver && !isSource && isReachedNow && Number(n.tx_count || 0) > 0;

    const baseRadius = isSource ? 11.8 : 9.2;
    const r = baseRadius * Math.max(0.85, Math.min(1.25, Math.sqrt(persisted.zoom)));

    ctx.save();
    ctx.fillStyle = "rgba(0, 0, 0, 0.52)";
    ctx.beginPath();
    ctx.ellipse(pt.gx, pt.gy + 2, r * 1.05, r * 0.46, 0, 0, Math.PI * 2);
    ctx.fill();

    if (persisted.isoMode) {
      ctx.strokeStyle = isSelected ? "rgba(212, 155, 75, 0.72)" : "rgba(138, 147, 164, 0.26)";
      ctx.lineWidth = isSelected ? 1.5 : 1;
      ctx.beginPath();
      ctx.moveTo(pt.gx, pt.gy);
      ctx.lineTo(pt.sx, pt.sy);
      ctx.stroke();
    }

    let coreHi = "#A6B0C2";
    let coreMid = "#7C8699";
    let coreDark = "#262C37";

    if (isSource) {
      coreHi = "#82F0DF";
      coreMid = "#2E9E8B";
      coreDark = "#10453C";
    } else if (!isObserver) {
      if (isRelay) {
        coreHi = "#9AC6F2";
        coreMid = "#4A80B8";
        coreDark = "#1B334E";
      } else if (isReachedNow) {
        coreHi = "#82AAD4";
        coreMid = "#3A6694";
        coreDark = "#162A40";
      } else {
        coreHi = "#5F6777";
        coreMid = "#3B414D";
        coreDark = "#171A21";
      }
    } else if (isActiveSender) {
      coreHi = "#B5CBE0";
      coreMid = "#6088B4";
      coreDark = "#213247";
    }

    const grad = ctx.createRadialGradient(
      pt.sx - r * 0.34,
      pt.sy - r * 0.36,
      r * 0.12,
      pt.sx,
      pt.sy,
      r
    );
    grad.addColorStop(0, coreHi);
    grad.addColorStop(0.55, coreMid);
    grad.addColorStop(1, coreDark);

    ctx.beginPath();
    ctx.arc(pt.sx, pt.sy, r, 0, Math.PI * 2);
    ctx.fillStyle = grad;
    ctx.fill();

    // Relay ring distinguishing forwarding relays from delivered leaf nodes
    if (isRelay) {
      ctx.beginPath();
      ctx.arc(pt.sx, pt.sy, r + 2.4, 0, Math.PI * 2);
      ctx.strokeStyle = "rgba(150, 194, 238, 0.55)";
      ctx.lineWidth = 1.1;
      ctx.stroke();
    }

    ctx.lineWidth = isSelected ? 2.2 : isActiveSender ? 1.9 : isHovered ? 1.8 : 1.05;
    ctx.strokeStyle = isSelected
      ? "#D49B4B"
      : isActiveSender
      ? "#6FA6E0"
      : isHovered
      ? "#DCE1EA"
      : isSource
      ? "#78F0DF"
      : "rgba(255, 255, 255, 0.24)";
    ctx.stroke();

    if (isSelected) {
      ctx.strokeStyle = "#D49B4B";
      ctx.lineWidth = 1.4;
      ctx.setLineDash([4, 3]);
      ctx.beginPath();
      ctx.arc(pt.sx, pt.sy, r + 5.5, 0, Math.PI * 2);
      ctx.stroke();
      ctx.setLineDash([]);
    }

    ctx.restore();
    return r;
  }

  function drawLabelsCollisionFree(projectedList) {
    if (persisted.labelMode === "off") return;
    const isObserver = persisted.viewMode === "observer";
    const placedBoxes = [];

    const nodeBoxes = projectedList.map((pt) => ({
      x1: pt.sx - 11,
      y1: pt.sy - 11,
      x2: pt.sx + 11,
      y2: pt.sy + 11,
    }));

    function overlaps(box, list) {
      for (let i = 0; i < list.length; i += 1) {
        const b = list[i];
        if (box.x1 < b.x2 && box.x2 > b.x1 && box.y1 < b.y2 && box.y2 > b.y1) {
          return true;
        }
      }
      return false;
    }

    ctx.save();
    ctx.font = "500 10.5px 'IBM Plex Mono', monospace";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";

    const ordered = projectedList.slice().sort((a, b) => {
      const aPri = Number(a.node.id) === persisted.selectedNodeId ? 2 : (!isObserver && Number(a.node.id) === 0 ? 1 : 0);
      const bPri = Number(b.node.id) === persisted.selectedNodeId ? 2 : (!isObserver && Number(b.node.id) === 0 ? 1 : 0);
      return bPri - aPri;
    });

    ordered.forEach((pt, idx) => {
      const n = pt.node;
      const nid = Number(n.id);
      const isSelected = nid === persisted.selectedNodeId;
      let labelText = "";
      if (persisted.labelMode === "visible") {
        labelText = String(n.short_id || n.visible_id || nid).slice(0, 10);
      } else {
        labelText = isObserver ? String(n.short_id || n.visible_id).slice(0, 8) : String(nid);
      }

      const textW = ctx.measureText(labelText).width + 8;
      const textH = 14;
      const r = pt.r || 10;
      const candidates = [
        [pt.sx, pt.sy - r - 10],
        [pt.sx, pt.sy + r + 10],
        [pt.sx + r + textW * 0.5 + 5, pt.sy],
        [pt.sx - r - textW * 0.5 - 5, pt.sy],
        [pt.sx + r + textW * 0.45, pt.sy - r - 7],
        [pt.sx - r - textW * 0.45, pt.sy - r - 7],
      ];

      let chosen = null;
      for (let c = 0; c < candidates.length; c += 1) {
        const cx = candidates[c][0];
        const cy = candidates[c][1];
        const box = {
          x1: cx - textW * 0.5,
          y1: cy - textH * 0.5,
          x2: cx + textW * 0.5,
          y2: cy + textH * 0.5,
        };
        const otherNodes = nodeBoxes.filter((_, nIdx) => projectedList[nIdx] !== pt);
        if (!overlaps(box, placedBoxes) && !overlaps(box, otherNodes)) {
          chosen = { cx, cy, box };
          break;
        }
      }

      if (!chosen && !isSelected && idx > 0) return;
      if (!chosen) {
        const cx = pt.sx;
        const cy = pt.sy - r - 10;
        chosen = {
          cx,
          cy,
          box: { x1: cx - textW * 0.5, y1: cy - textH * 0.5, x2: cx + textW * 0.5, y2: cy + textH * 0.5 },
        };
      }

      placedBoxes.push(chosen.box);
      ctx.fillStyle = "rgba(9, 11, 15, 0.86)";
      ctx.fillRect(chosen.box.x1, chosen.box.y1, textW, textH);
      if (isSelected) {
        ctx.strokeStyle = "rgba(212, 155, 75, 0.85)";
        ctx.lineWidth = 1;
        ctx.strokeRect(chosen.box.x1, chosen.box.y1, textW, textH);
      }
      ctx.fillStyle = isSelected ? "#F0C16B" : "#C7D0DF";
      ctx.fillText(labelText, chosen.cx, chosen.cy + 0.5);
    });
    ctx.restore();
  }

  function drawFrame(nowMs) {
    const dtSec = Math.min(0.1, Math.max(0, (nowMs - lastFrameMs) / 1000));
    lastFrameMs = nowMs;

    if (persisted.playing) {
      persisted.simTime += dtSec * persisted.speed * 0.9;
      if (persisted.simTime > timelineMax) {
        persisted.simTime = 0.0;
      }
      syncToolbar();
    }

    const rect = canvas.getBoundingClientRect();
    const w = rect.width;
    const h = rect.height;
    ctx.clearRect(0, 0, w, h);

    drawBackgroundGrid(w, h);

    const projectedMap = new Map();
    const projectedList = nodes.map((n) => {
      const lp = layoutPosMap.get(Number(n.id));
      const xUse = lp ? lp.nx : Number(n.x);
      const yUse = lp ? lp.ny : Number(n.y);
      const pt = projectCoord(xUse, yUse, n.degree, w, h);
      const entry = { node: n, ...pt };
      projectedMap.set(Number(n.id), entry);
      return entry;
    });
    projectedList.sort((a, b) => a.depth - b.depth);
    lastScreenNodes = projectedList;

    const screenEdges = [];
    if (persisted.viewMode === "overlay") {
      allEvalEdges.forEach(([u, v, ek]) => {
        const p1 = projectedMap.get(u);
        const p2 = projectedMap.get(v);
        if (!p1 || !p2) return;
        const inGt = gtEdgeSet.has(ek);
        const inInf = infEdgeSet.has(ek);
        const kind = (inGt && inInf) ? "tp" : (!inGt && inInf) ? "fp" : "fn";
        screenEdges.push({ u, v, ek, p1, p2, kind });
      });
    } else if (persisted.viewMode === "ground_truth") {
      gtEdges.forEach((edge) => {
        const u = Math.min(Number(edge[0]), Number(edge[1]));
        const v = Math.max(Number(edge[0]), Number(edge[1]));
        const p1 = projectedMap.get(u);
        const p2 = projectedMap.get(v);
        if (!p1 || !p2) return;
        screenEdges.push({ u, v, ek: `${u}-${v}`, p1, p2, kind: "truth" });
      });
    } else if (persisted.viewMode === "observer") {
      infEdges.forEach((edge) => {
        const u = Math.min(Number(edge[0]), Number(edge[1]));
        const v = Math.max(Number(edge[0]), Number(edge[1]));
        const p1 = projectedMap.get(u);
        const p2 = projectedMap.get(v);
        if (!p1 || !p2) return;
        screenEdges.push({ u, v, ek: `${u}-${v}`, p1, p2, kind: "inferred" });
      });
    }
    lastScreenEdges = screenEdges;

    screenEdges.forEach((edge) => {
      const { u, v, ek, p1, p2, kind } = edge;
      const isSelectedEdge = ek === persisted.selectedEdgeKey;
      const isHoveredEdge = ek === hoverEdgeKey;

      ctx.save();
      if (isSelectedEdge || isHoveredEdge) {
        ctx.beginPath();
        ctx.moveTo(p1.sx, p1.sy);
        ctx.lineTo(p2.sx, p2.sy);
        ctx.strokeStyle = isSelectedEdge ? "rgba(212, 155, 75, 0.34)" : "rgba(220, 225, 234, 0.25)";
        ctx.lineWidth = isSelectedEdge ? 6.0 : 4.2;
        ctx.stroke();
      }

      ctx.beginPath();
      ctx.moveTo(p1.sx, p1.sy);
      ctx.lineTo(p2.sx, p2.sy);
      if (isSelectedEdge) {
        ctx.strokeStyle = "#D49B4B";
        ctx.lineWidth = 2.6;
        if (kind === "fp" || kind === "fn") ctx.setLineDash([5, 3]);
      } else if (kind === "tp") {
        ctx.strokeStyle = isHoveredEdge ? "#4BC8B3" : "rgba(46, 158, 139, 0.92)";
        ctx.lineWidth = isHoveredEdge ? 2.8 : 2.1;
      } else if (kind === "fp") {
        ctx.strokeStyle = isHoveredEdge ? "#F07A7A" : "rgba(209, 91, 91, 0.94)";
        ctx.lineWidth = isHoveredEdge ? 2.7 : 2.0;
        ctx.setLineDash([5, 3]);
      } else if (kind === "fn") {
        ctx.strokeStyle = isHoveredEdge ? "#9BA6BA" : "rgba(92, 102, 120, 0.48)";
        ctx.lineWidth = isHoveredEdge ? 2.1 : 1.25;
        ctx.setLineDash([4, 4]);
      } else if (kind === "truth") {
        ctx.strokeStyle = isHoveredEdge ? "#9BA6BA" : "rgba(92, 102, 120, 0.56)";
        ctx.lineWidth = isHoveredEdge ? 2.2 : 1.3;
      } else {
        ctx.strokeStyle = isHoveredEdge ? "#7DB4EE" : "rgba(74, 128, 184, 0.88)";
        ctx.lineWidth = isHoveredEdge ? 2.7 : 1.9;
      }
      ctx.stroke();
      ctx.setLineDash([]);

      if (isSelectedEdge) {
        const mx = (p1.sx + p2.sx) * 0.5;
        const my = (p1.sy + p2.sy) * 0.5;
        const tag = persisted.viewMode === "observer" ? "link" : `${u}<->${v}`;
        ctx.font = "600 9.5px 'IBM Plex Mono', monospace";
        const tw = ctx.measureText(tag).width + 8;
        ctx.fillStyle = "rgba(9, 11, 15, 0.92)";
        ctx.fillRect(mx - tw * 0.5, my - 7, tw, 14);
        ctx.strokeStyle = "#D49B4B";
        ctx.lineWidth = 1;
        ctx.strokeRect(mx - tw * 0.5, my - 7, tw, 14);
        ctx.fillStyle = "#F0C16B";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(tag, mx, my + 0.5);
      }
      ctx.restore();
    });

    const activeSenderIds = new Set();

    if (persisted.showPackets) {
      if (persisted.viewMode === "observer") {
        const drawnSenders = new Set();
        traceItems.forEach((tx) => {
          const elapsed = persisted.simTime - tx.time;
          if (elapsed < 0 || elapsed > 0.9) return;
          activeSenderIds.add(tx.sender);
          const stampKey = `${tx.sender}-${tx.time.toFixed(4)}`;
          if (drawnSenders.has(stampKey)) return;
          drawnSenders.add(stampKey);
          const sp = projectedMap.get(tx.sender);
          if (!sp) return;

          const p1 = elapsed / 0.9;
          const p2 = ((elapsed - 0.18) / 0.9);
          ctx.save();
          ctx.strokeStyle = `rgba(74, 128, 184, ${(1 - p1) * 0.92})`;
          ctx.lineWidth = 2.0;
          ctx.beginPath();
          ctx.arc(sp.sx, sp.sy, 11 + p1 * 34, 0, Math.PI * 2);
          ctx.stroke();

          if (p2 > 0 && p2 < 1) {
            ctx.strokeStyle = `rgba(212, 155, 75, ${(1 - p2) * 0.65})`;
            ctx.lineWidth = 1.4;
            ctx.beginPath();
            ctx.arc(sp.sx, sp.sy, 11 + p2 * 26, 0, Math.PI * 2);
            ctx.stroke();
          }
          ctx.restore();
        });
      } else {
        const activeHops = [];
        traceItems.forEach((tx) => {
          if (persisted.simTime < tx.time - 1e-6 || persisted.simTime > tx.endTime + 1e-6) return;
          activeSenderIds.add(tx.sender);
          if (tx.receiver === null) return;
          const sp = projectedMap.get(tx.sender);
          const rp = projectedMap.get(tx.receiver);
          if (!sp || !rp) return;
          const denom = Math.max(0.05, tx.endTime - tx.time);
          const prog = Math.min(1, Math.max(0, (persisted.simTime - tx.time) / denom));
          const px = sp.sx + (rp.sx - sp.sx) * prog;
          const py = sp.sy + (rp.sy - sp.sy) * prog;
          const tailProg = Math.max(0, prog - 0.24);
          const tx0 = sp.sx + (rp.sx - sp.sx) * tailProg;
          const ty0 = sp.sy + (rp.sy - sp.sy) * tailProg;
          activeHops.push({ tx, sp, rp, px, py, tx0, ty0 });
        });

        activeHops.forEach(({ tx, sp, rp, px, py, tx0, ty0 }) => {
          ctx.save();
          ctx.strokeStyle = "rgba(111, 166, 224, 0.72)";
          ctx.lineWidth = 2.1;
          ctx.beginPath();
          ctx.moveTo(sp.sx, sp.sy);
          ctx.lineTo(rp.sx, rp.sy);
          ctx.stroke();

          ctx.strokeStyle = "rgba(212, 155, 75, 0.78)";
          ctx.lineWidth = 3.0;
          ctx.beginPath();
          ctx.moveTo(tx0, ty0);
          ctx.lineTo(px, py);
          ctx.stroke();

          ctx.fillStyle = "#F5C66D";
          ctx.strokeStyle = "#DCE1EA";
          ctx.lineWidth = 1.4;
          ctx.beginPath();
          ctx.arc(px, py, 4.4, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();

          if (activeHops.length <= 10) {
            ctx.font = "600 9.5px 'IBM Plex Mono', monospace";
            ctx.fillStyle = "#F5C66D";
            ctx.textAlign = "left";
            ctx.textBaseline = "bottom";
            ctx.fillText(`T${tx.ttl}`, px + 6, py - 3);
          }
          ctx.restore();
        });
      }
    }

    projectedList.forEach((pt) => {
      const nid = Number(pt.node.id);
      pt.r = drawSphereNode(
        pt,
        pt.node,
        nid === persisted.selectedNodeId,
        nid === hoverNodeId,
        activeSenderIds.has(nid)
      );
    });
    drawLabelsCollisionFree(projectedList);

    rafId = requestAnimationFrame(drawFrame);
  }

  function findNodeAt(mx, my) {
    for (let i = lastScreenNodes.length - 1; i >= 0; i -= 1) {
      const pt = lastScreenNodes[i];
      if (Math.hypot(pt.sx - mx, pt.sy - my) <= 15) {
        return pt;
      }
    }
    return null;
  }

  function findEdgeAt(mx, my) {
    let best = null;
    let bestDist = 7.5;
    for (let i = 0; i < lastScreenEdges.length; i += 1) {
      const edge = lastScreenEdges[i];
      const ax = edge.p1.sx;
      const ay = edge.p1.sy;
      const bx = edge.p2.sx;
      const by = edge.p2.sy;
      const dx = bx - ax;
      const dy = by - ay;
      const lenSq = dx * dx + dy * dy;
      if (lenSq < 1e-4) continue;
      const t = Math.max(0, Math.min(1, ((mx - ax) * dx + (my - ay) * dy) / lenSq));
      const d = Math.hypot(mx - (ax + t * dx), my - (ay + t * dy));
      if (d <= bestDist) {
        bestDist = d;
        best = edge;
      }
    }
    return best;
  }

  function showEdgeTooltip(edge, mx, my) {
    if (!tooltip) return;
    const n1 = nodeMap.get(Number(edge.u));
    const n2 = nodeMap.get(Number(edge.v));
    tooltip.hidden = false;
    tooltip.style.left = `${Math.min(mx + 12, Math.max(12, canvas.clientWidth - 255))}px`;
    tooltip.style.top = `${Math.max(10, my - 10)}px`;

    const v1 = n1 ? String(n1.short_id || n1.visible_id) : String(edge.u);
    const v2 = n2 ? String(n2.short_id || n2.visible_id) : String(edge.v);

    if (persisted.viewMode === "observer") {
      tooltip.innerHTML =
        `<div style="font-family:'IBM Plex Mono',monospace;color:#6FA6E0;font-weight:600;">Observer-Inferred Link</div>` +
        `<div>A: <code>${v1}</code></div>` +
        `<div>B: <code>${v2}</code></div>` +
        `<div>Basis: Announcement neighbour list</div>`;
    } else {
      const kindMap = {
        tp: "True Positive (TP)",
        fp: "False Positive (FP)",
        fn: "False Negative (FN)",
        truth: "Ground Truth Edge",
        inferred: "Observer-Inferred",
      };
      tooltip.innerHTML =
        `<div style="font-family:'IBM Plex Mono',monospace;color:#D49B4B;font-weight:600;">node-${edge.u} <-> node-${edge.v}</div>` +
        `<div>Status: ${kindMap[edge.kind] || edge.kind}</div>` +
        `<div>Visible A: <code>${v1}</code></div>` +
        `<div>Visible B: <code>${v2}</code></div>`;
    }
  }

  function showTooltip(pt, mx, my) {
    if (!tooltip) return;
    const n = pt.node;
    tooltip.hidden = false;
    tooltip.style.left = `${Math.min(mx + 12, Math.max(12, canvas.clientWidth - 255))}px`;
    tooltip.style.top = `${Math.max(10, my - 10)}px`;

    if (persisted.viewMode === "observer") {
      const ann = n.announcement || {};
      const disclosedCount = Array.isArray(ann.neighbours) ? ann.neighbours.length : 0;
      tooltip.innerHTML =
        `<div style="font-family:'IBM Plex Mono',monospace;color:#6FA6E0;font-weight:600;">Observer View (Public)</div>` +
        `<div>Visible ID: <code>${String(n.short_id || n.visible_id)}</code></div>` +
        `<div>Observed TXs: ${Number(n.tx_count || 0)}</div>` +
        `<div>Disclosed neighbours: ${disclosedCount}</div>`;
    } else {
      const deliv = n.delivery_time !== null && n.delivery_time !== undefined
        ? `${Number(n.delivery_time).toFixed(2)} u`
        : "Not reached";
      tooltip.innerHTML =
        `<div style="font-family:'IBM Plex Mono',monospace;color:#D49B4B;font-weight:600;">node-${n.id} (Evaluator)</div>` +
        `<div>Visible ID: <code>${String(n.short_id || n.visible_id)}</code></div>` +
        `<div>Truth degree: ${n.degree} · Inferred: ${Array.isArray(n.inferred_neighbours) ? n.inferred_neighbours.length : 0}</div>` +
        `<div>Delivery sim time: ${deliv}</div>`;
    }
  }

  function onMouseMove(e) {
    if (resizingSplit) {
      const dy = e.clientY - resizeStartY;
      const nextStageH = Math.max(220, Math.min(620, resizeStartStageH + dy));
      const actualDelta = nextStageH - resizeStartStageH;
      const nextDockH = Math.max(95, Math.min(340, resizeStartDockH - actualDelta));
      persisted.stageHeight = nextStageH;
      persisted.dockHeight = nextDockH;
      stage.style.height = `${nextStageH}px`;
      if (eventScroll) eventScroll.style.height = `${nextDockH}px`;
      return;
    }

    const rect = canvas.getBoundingClientRect();
    const mx = e.clientX - rect.left;
    const my = e.clientY - rect.top;

    if (draggingCanvas) {
      const dx = e.clientX - dragStartX;
      const dy = e.clientY - dragStartY;
      if (Math.hypot(dx, dy) > 3) dragMoved = true;
      persisted.panX = dragPanStartX + dx;
      persisted.panY = dragPanStartY + dy;
      return;
    }

    const hit = findNodeAt(mx, my);
    if (hit) {
      hoverNodeId = Number(hit.node.id);
      hoverEdgeKey = null;
      stage.style.cursor = "pointer";
      showTooltip(hit, mx, my);
    } else {
      hoverNodeId = null;
      const hitEdge = findEdgeAt(mx, my);
      if (hitEdge) {
        hoverEdgeKey = hitEdge.ek;
        stage.style.cursor = "pointer";
        showEdgeTooltip(hitEdge, mx, my);
      } else {
        hoverEdgeKey = null;
        stage.style.cursor = draggingCanvas ? "grabbing" : "grab";
        if (tooltip) tooltip.hidden = true;
      }
    }
  }

  function onMouseDown(e) {
    draggingCanvas = true;
    dragMoved = false;
    dragStartX = e.clientX;
    dragStartY = e.clientY;
    dragPanStartX = persisted.panX;
    dragPanStartY = persisted.panY;
    stage.classList.add("is-dragging");
  }

  function onMouseUp(e) {
    if (resizingSplit) {
      resizingSplit = false;
      resizer && resizer.classList.remove("is-resizing");
      resize();
      return;
    }
    if (!draggingCanvas) return;
    draggingCanvas = false;
    stage.classList.remove("is-dragging");
    if (!dragMoved) {
      const rect = canvas.getBoundingClientRect();
      const mx = e.clientX - rect.left;
      const my = e.clientY - rect.top;
      const hit = findNodeAt(mx, my);
      if (hit) {
        persisted.selectedNodeId = Number(hit.node.id);
        persisted.selectedEdgeKey = null;
        if (typeof setStateValue === "function") {
          persisted.clickSeq += 1;
          setStateValue("canvas_pick", {
            kind: "node",
            slot: Number(hit.node.id),
            mode: persisted.viewMode,
            seq: persisted.clickSeq,
          });
        }
      } else {
        const hitEdge = findEdgeAt(mx, my);
        if (hitEdge) {
          persisted.selectedEdgeKey = hitEdge.ek;
          if (typeof setStateValue === "function") {
            persisted.clickSeq += 1;
            setStateValue("canvas_pick", {
              kind: "edge",
              u: Number(hitEdge.u),
              v: Number(hitEdge.v),
              mode: persisted.viewMode,
              seq: persisted.clickSeq,
            });
          }
        }
      }
    }
  }

  function onResizerDown(e) {
    e.preventDefault();
    resizingSplit = true;
    resizeStartY = e.clientY;
    resizeStartStageH = persisted.stageHeight;
    resizeStartDockH = persisted.dockHeight;
    resizer && resizer.classList.add("is-resizing");
  }

  function onResizerDblClick() {
    persisted.stageHeight = defaultStageH;
    persisted.dockHeight = 165;
    stage.style.height = `${persisted.stageHeight}px`;
    if (eventScroll) eventScroll.style.height = `${persisted.dockHeight}px`;
    resize();
  }

  function onMouseLeave() {
    draggingCanvas = false;
    stage.classList.remove("is-dragging");
    hoverNodeId = null;
    hoverEdgeKey = null;
    stage.style.cursor = "grab";
    if (tooltip) tooltip.hidden = true;
  }

  function onWheel(e) {
    e.preventDefault();
    const factor = e.deltaY < 0 ? 1.1 : 0.9;
    persisted.zoom = Math.max(0.55, Math.min(2.6, persisted.zoom * factor));
    syncToolbar();
  }

  function onModeClick() {
    if (forcedMode) return;
    const order = ["observer", "ground_truth", "overlay"];
    const nextIdx = (order.indexOf(persisted.viewMode) + 1) % order.length;
    persisted.viewMode = order[nextIdx];
    buildEventDockHeader();
    syncEventDock(true);
    syncToolbar();
  }

  function onProjClick() {
    persisted.isoMode = !persisted.isoMode;
    syncToolbar();
  }

  function onLabelsClick() {
    const order = ["id", "visible", "off"];
    const nextIdx = (order.indexOf(persisted.labelMode) + 1) % order.length;
    persisted.labelMode = order[nextIdx];
    syncToolbar();
  }

  function onDockClick() {
    if (!allowDock) return;
    persisted.showDock = !persisted.showDock;
    syncEventDock(true);
    syncToolbar();
  }

  function onRunClick() {
    persisted.playing = true;
    lastFrameMs = performance.now();
    syncToolbar();
  }

  function onPauseClick() {
    persisted.playing = false;
    syncToolbar();
  }

  function onStepClick() {
    persisted.playing = false;
    const stepTargets = distinctTimes.map((t) => Math.min(timelineMax, t + 0.12));
    const nextT = stepTargets.find((t) => t > persisted.simTime + 1e-4);
    persisted.simTime = nextT !== undefined ? nextT : 0.0;
    syncToolbar();
  }

  function onResetClick() {
    persisted.playing = false;
    persisted.simTime = 0.0;
    syncToolbar();
  }

  function onSpeedChange(e) {
    persisted.speed = Number(e.target.value) || 1.0;
    syncToolbar();
  }

  function onScrubberInput(e) {
    persisted.playing = false;
    const val = Number(e.target.value) || 0;
    persisted.simTime = (val / 1000) * timelineMax;
    syncToolbar();
  }

  function onPktClick() {
    persisted.showPackets = !persisted.showPackets;
    syncToolbar();
  }

  function onZoomIn() {
    persisted.zoom = Math.min(2.6, persisted.zoom * 1.15);
    syncToolbar();
  }

  function onZoomOut() {
    persisted.zoom = Math.max(0.55, persisted.zoom / 1.15);
    syncToolbar();
  }

  function onZoomReset() {
    persisted.zoom = 1.0;
    persisted.panX = 0;
    persisted.panY = 0;
    syncToolbar();
  }

  function onEvSearchInput(e) {
    persisted.evSearch = String(e.target.value || "");
    syncEventDock(true);
  }

  function onEvTtlChange(e) {
    persisted.evTtl = String(e.target.value || "all");
    syncEventDock(true);
  }

  function onEvStatusClick(e) {
    const stVal = e.currentTarget.dataset.evStatus || "all";
    persisted.evStatus = stVal;
    syncStatusPills();
    syncEventDock(true);
  }

  function onEventRowClick(e) {
    const row = e.target.closest("tr[data-ev-idx]");
    if (!row) return;
    const idx = Number(row.dataset.evIdx);
    const tx = traceItems[idx];
    if (!tx) return;
    persisted.playing = false;
    persisted.simTime = Math.min(timelineMax, tx.time + 0.12);
    persisted.selectedNodeId = tx.sender;
    persisted.selectedEdgeKey = null;
    if (typeof setStateValue === "function") {
      persisted.clickSeq += 1;
      setStateValue("canvas_pick", {
        kind: "node",
        slot: Number(tx.sender),
        mode: persisted.viewMode,
        seq: persisted.clickSeq,
      });
    }
    syncEventDock(true);
    syncToolbar();
  }

  const ro = new ResizeObserver(resize);
  ro.observe(stage);
  resize();
  populateTtlFilter();
  syncStatusPills();
  buildTimelineTicks();
  buildEventDockHeader();
  syncEventDock(true);
  syncToolbar();

  canvas.addEventListener("mousemove", onMouseMove);
  window.addEventListener("mousemove", onMouseMove);
  canvas.addEventListener("mousedown", onMouseDown);
  window.addEventListener("mouseup", onMouseUp);
  canvas.addEventListener("mouseleave", onMouseLeave);
  canvas.addEventListener("wheel", onWheel, { passive: false });

  resizer && resizer.addEventListener("mousedown", onResizerDown);
  resizer && resizer.addEventListener("dblclick", onResizerDblClick);

  modeBtn && modeBtn.addEventListener("click", onModeClick);
  projBtn && projBtn.addEventListener("click", onProjClick);
  labelsBtn && labelsBtn.addEventListener("click", onLabelsClick);
  dockBtn && dockBtn.addEventListener("click", onDockClick);
  runBtn && runBtn.addEventListener("click", onRunClick);
  pauseBtn && pauseBtn.addEventListener("click", onPauseClick);
  stepBtn && stepBtn.addEventListener("click", onStepClick);
  resetBtn && resetBtn.addEventListener("click", onResetClick);
  speedSel && speedSel.addEventListener("change", onSpeedChange);
  scrubber && scrubber.addEventListener("input", onScrubberInput);
  pktBtn && pktBtn.addEventListener("click", onPktClick);
  zoomInBtn && zoomInBtn.addEventListener("click", onZoomIn);
  zoomOutBtn && zoomOutBtn.addEventListener("click", onZoomOut);
  zoomResetBtn && zoomResetBtn.addEventListener("click", onZoomReset);
  evSearchEl && evSearchEl.addEventListener("input", onEvSearchInput);
  evTtlEl && evTtlEl.addEventListener("change", onEvTtlChange);
  statusPillBtns.forEach((btn) => btn.addEventListener("click", onEvStatusClick));
  eventTbody && eventTbody.addEventListener("click", onEventRowClick);

  rafId = requestAnimationFrame(drawFrame);

  function cleanup() {
    if (rafId !== null) cancelAnimationFrame(rafId);
    ro.disconnect();
    canvas.removeEventListener("mousemove", onMouseMove);
    window.removeEventListener("mousemove", onMouseMove);
    canvas.removeEventListener("mousedown", onMouseDown);
    window.removeEventListener("mouseup", onMouseUp);
    canvas.removeEventListener("mouseleave", onMouseLeave);
    canvas.removeEventListener("wheel", onWheel);
    resizer && resizer.removeEventListener("mousedown", onResizerDown);
    resizer && resizer.removeEventListener("dblclick", onResizerDblClick);
    modeBtn && modeBtn.removeEventListener("click", onModeClick);
    projBtn && projBtn.removeEventListener("click", onProjClick);
    labelsBtn && labelsBtn.removeEventListener("click", onLabelsClick);
    dockBtn && dockBtn.removeEventListener("click", onDockClick);
    runBtn && runBtn.removeEventListener("click", onRunClick);
    pauseBtn && pauseBtn.removeEventListener("click", onPauseClick);
    stepBtn && stepBtn.removeEventListener("click", onStepClick);
    resetBtn && resetBtn.removeEventListener("click", onResetClick);
    speedSel && speedSel.removeEventListener("change", onSpeedChange);
    scrubber && scrubber.removeEventListener("input", onScrubberInput);
    pktBtn && pktBtn.removeEventListener("click", onPktClick);
    zoomInBtn && zoomInBtn.removeEventListener("click", onZoomIn);
    zoomOutBtn && zoomOutBtn.removeEventListener("click", onZoomOut);
    zoomResetBtn && zoomResetBtn.removeEventListener("click", onZoomReset);
    evSearchEl && evSearchEl.removeEventListener("input", onEvSearchInput);
    evTtlEl && evTtlEl.removeEventListener("change", onEvTtlChange);
    statusPillBtns.forEach((btn) => btn.removeEventListener("click", onEvStatusClick));
    eventTbody && eventTbody.removeEventListener("click", onEventRowClick);
  }

  _ST.set(parentElement, { persisted, cleanup });
  return cleanup;
}
"""

_MESH_CANVAS = st.components.v2.component(
    "dconn_mesh_canvas",
    html=_MESH_CANVAS_HTML,
    css=_MESH_CANVAS_CSS,
    js=_MESH_CANVAS_JS,
)


def build_mesh_canvas_payload(
    snapshot: LiveGraphSnapshot,
    *,
    title: str,
    badge: str = "TRACE REPLAY",
    initial_view_mode: str = "observer",
    force_view_mode: str | None = None,
    height: int = 420,
    selected_node_id: int | None = 0,
    selected_edge: tuple[int, int] | None = None,
    selection_kind: str = "node",
    show_event_dock: bool = False,
    event_dock_height: int = 155,
) -> tuple[dict[str, object], dict[int, int]]:
    """Serialize snapshot for the browser component, strictly stripping evaluator data in Observer mode."""
    req_selected = 0 if selected_node_id is None else int(selected_node_id)

    if force_view_mode == "observer":
        # Sort nodes by visible_id rather than internal node ID so Observer payloads
        # never leak node-0 / topology ordering or evaluator-only fields.
        ordered_nodes = sorted(
            snapshot.nodes,
            key=lambda n: (str(n.get("visible_id", "")), int(n["id"])),
        )
        true_to_slot: dict[int, int] = {}
        slot_to_true: dict[int, int] = {}
        sanitized_nodes: list[dict[str, object]] = []

        for slot, node in enumerate(ordered_nodes):
            true_id = int(node["id"])
            true_to_slot[true_id] = slot
            slot_to_true[slot] = true_id

            ann = node.get("announcement")
            sanitized_ann: dict[str, object] | None = None
            if isinstance(ann, dict):
                sanitized_ann = {
                    k: v
                    for k, v in ann.items()
                    if k in ("identity", "epoch", "protocol_version", "announcement_id", "neighbours")
                }
                if "neighbours" in sanitized_ann and isinstance(sanitized_ann["neighbours"], list):
                    sanitized_ann["neighbours"] = [str(x) for x in sanitized_ann["neighbours"]]

            sanitized_nodes.append(
                {
                    "id": slot,
                    "x": float(node["x"]),
                    "y": float(node["y"]),
                    "visible_id": str(node["visible_id"]),
                    "short_id": str(node["short_id"]),
                    "tx_count": int(node.get("tx_count", 0)),
                    "announcement": sanitized_ann,
                }
            )

        sanitized_inferred = [
            [true_to_slot[int(u)], true_to_slot[int(v)]]
            for u, v in snapshot.inferred_edges
            if int(u) in true_to_slot and int(v) in true_to_slot
        ]
        inferred_pair_set = {
            (min(int(u), int(v)), max(int(u), int(v)))
            for u, v in snapshot.inferred_edges
        }
        sanitized_edge: list[int] | None = None
        if selection_kind == "edge" and selected_edge is not None and len(selected_edge) == 2:
            su, sv = int(selected_edge[0]), int(selected_edge[1])
            pair = (min(su, sv), max(su, sv))
            if pair in inferred_pair_set and su in true_to_slot and sv in true_to_slot:
                sanitized_edge = sorted([true_to_slot[su], true_to_slot[sv]])
        effective_kind = "edge" if sanitized_edge is not None else "node"

        sanitized_txs = [
            {
                "sender": true_to_slot[int(tx["sender"])],
                "ttl": int(tx["ttl"]),
                "time": float(tx["time"]),
                "sender_visible": str(tx["sender_visible"]),
            }
            for tx in snapshot.transmissions
            if int(tx["sender"]) in true_to_slot
        ]

        payload: dict[str, object] = json.loads(
            json.dumps(
                {
                    "title": title,
                    "badge": badge,
                    "scenario": snapshot.scenario,
                    "node_count": snapshot.node_count,
                    "seed": snapshot.seed,
                    "epoch": snapshot.epoch,
                    "initial_view_mode": "observer",
                    "force_view_mode": "observer",
                    "height": height,
                    "show_event_dock": show_event_dock,
                    "event_dock_height": int(event_dock_height),
                    "selected_node_id": true_to_slot.get(req_selected, 0),
                    "selected_edge": sanitized_edge,
                    "selection_kind": effective_kind,
                    "nodes": sanitized_nodes,
                    "ground_truth_edges": [],
                    "inferred_edges": sanitized_inferred,
                    "transmissions": sanitized_txs,
                }
            )
        )
        return payload, slot_to_true

    # Evaluator modes receive full truth topology and hop edges
    eval_slot_map = {int(n["id"]): int(n["id"]) for n in snapshot.nodes}
    eval_edge: list[int] | None = None
    if selection_kind == "edge" and selected_edge is not None and len(selected_edge) == 2:
        eval_edge = sorted([int(selected_edge[0]), int(selected_edge[1])])
    eval_kind = "edge" if eval_edge is not None else "node"

    payload = json.loads(
        json.dumps(
            {
                "title": title,
                "badge": badge,
                "scenario": snapshot.scenario,
                "node_count": snapshot.node_count,
                "seed": snapshot.seed,
                "epoch": snapshot.epoch,
                "initial_view_mode": initial_view_mode,
                "force_view_mode": force_view_mode,
                "height": height,
                "show_event_dock": show_event_dock,
                "event_dock_height": int(event_dock_height),
                "selected_node_id": req_selected,
                "selected_edge": eval_edge,
                "selection_kind": eval_kind,
                "nodes": snapshot.nodes,
                "ground_truth_edges": snapshot.ground_truth_edges,
                "inferred_edges": snapshot.inferred_edges,
                "transmissions": snapshot.transmissions,
            }
        )
    )
    return payload, eval_slot_map


def render_mesh_canvas(
    snapshot: LiveGraphSnapshot,
    *,
    key: str,
    title: str,
    badge: str = "TRACE REPLAY",
    initial_view_mode: str = "observer",
    force_view_mode: str | None = None,
    height: int = 420,
    selected_node_id: int | None = 0,
    selected_edge: tuple[int, int] | None = None,
    selection_kind: str = "node",
    show_event_dock: bool = False,
    event_dock_height: int = 155,
) -> int:
    """Mount the 2.5D mesh simulator canvas and return selected true node ID."""
    payload, slot_to_true = build_mesh_canvas_payload(
        snapshot,
        title=title,
        badge=badge,
        initial_view_mode=initial_view_mode,
        force_view_mode=force_view_mode,
        height=height,
        selected_node_id=selected_node_id,
        selected_edge=selected_edge,
        selection_kind=selection_kind,
        show_event_dock=show_event_dock,
        event_dock_height=event_dock_height,
    )
    res = _MESH_CANVAS(
        key=key,
        data=payload,
        default={"canvas_pick": None},
        on_canvas_pick_change=lambda: None,
    )
    fallback_id = 0 if selected_node_id is None else int(selected_node_id)
    expected_mode = str(force_view_mode or initial_view_mode)
    pick = getattr(res, "canvas_pick", None)
    seq_state_key = f"{key}_last_pick_seq"
    sel_state_key = f"{key}_selection"
    if isinstance(pick, dict) and pick.get("seq") is not None:
        if pick.get("seq") != st.session_state.get(seq_state_key):
            st.session_state[seq_state_key] = pick.get("seq")
            if str(pick.get("mode", "")) == expected_mode:
                kind = str(pick.get("kind", "node"))
                if kind == "edge":
                    try:
                        u_true = slot_to_true.get(int(pick["u"]))
                        v_true = slot_to_true.get(int(pick["v"]))
                        if u_true is not None and v_true is not None and u_true != v_true:
                            edge_pair = tuple(sorted((int(u_true), int(v_true))))
                            st.session_state[sel_state_key] = {
                                "kind": "edge",
                                "node_id": fallback_id,
                                "edge": edge_pair,
                                "seq": pick.get("seq"),
                            }
                            return fallback_id
                    except (TypeError, ValueError, KeyError):
                        return fallback_id
                try:
                    picked_node = slot_to_true.get(int(pick["slot"]), fallback_id)
                    st.session_state[sel_state_key] = {
                        "kind": "node",
                        "node_id": picked_node,
                        "edge": None,
                        "seq": pick.get("seq"),
                    }
                    return picked_node
                except (TypeError, ValueError, KeyError):
                    return fallback_id
    return fallback_id
