"""Level 5 collapsible and vertically drag-resizable Bottom Utility Console (CCv2)."""

from __future__ import annotations

import json

import streamlit as st

_UTILITY_HTML = """
<div class="dconn-util-shell">
  <div class="dconn-util-resizer" id="util-resizer" title="Drag vertically to resize Bottom Utility Panel (double-click to reset)" role="separator" aria-orientation="horizontal">
    <span class="dconn-util-grip"></span>
  </div>
  <div class="dconn-util-bar">
    <div class="dconn-util-tabs" id="util-tabs" role="tablist"></div>
    <div class="dconn-util-tools">
      <input type="text" id="util-filter" class="dconn-util-input" placeholder="Filter entries..." aria-label="Filter utility console entries" />
      <span class="dconn-util-count" id="util-count">0</span>
    </div>
  </div>
  <div class="dconn-util-scroll" id="util-scroll">
    <table class="dconn-util-table">
      <thead>
        <tr>
          <th style="width:120px;">Source</th>
          <th style="width:84px;">Level</th>
          <th>Message / Record</th>
        </tr>
      </thead>
      <tbody id="util-tbody"></tbody>
    </table>
  </div>
</div>
"""

_UTILITY_CSS = """
.dconn-util-shell {
    margin-top: 6px;
    background: #0E1117;
    border: 1px solid #242936;
    border-radius: 2px;
    color: #DCE1EA;
    font-family: 'IBM Plex Mono', monospace;
}

.dconn-util-resizer {
    height: 7px;
    background: #161A22;
    border-bottom: 1px solid #242936;
    cursor: row-resize;
    display: flex;
    align-items: center;
    justify-content: center;
}

.dconn-util-resizer:hover,
.dconn-util-resizer.is-resizing {
    background: #1E2838;
    border-color: #4A80B8;
}

.dconn-util-grip {
    width: 34px;
    height: 2px;
    border-radius: 1px;
    background: #4C566A;
}

.dconn-util-bar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    padding: 4px 8px;
    background: #14171E;
    border-bottom: 1px solid #242936;
}

.dconn-util-tabs {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
}

.dconn-util-tab {
    background: #101319;
    color: #8A93A4;
    border: 1px solid #242936;
    border-radius: 2px;
    padding: 2px 8px;
    font-family: 'IBM Plex Mono', monospace;
    font-size: 10.5px;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    cursor: pointer;
}

.dconn-util-tab.is-active {
    background: #1B283A;
    border-color: #4A80B8;
    color: #DCE1EA;
    font-weight: 600;
}

.dconn-util-tools {
    display: flex;
    align-items: center;
    gap: 6px;
}

.dconn-util-input {
    background: #0D0F14;
    color: #DCE1EA;
    border: 1px solid #2E3545;
    border-radius: 2px;
    padding: 2px 6px;
    font-family: 'IBM Plex Mono', monospace;
    font-size: 10.5px;
    width: 170px;
}

.dconn-util-count {
    font-size: 10px;
    color: #6FA6E0;
    background: #0D0F14;
    border: 1px solid #242936;
    padding: 1px 5px;
    border-radius: 2px;
}

.dconn-util-scroll {
    height: 160px;
    overflow-y: auto;
}

.dconn-util-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 11px;
    font-variant-numeric: tabular-nums;
}

.dconn-util-table th {
    position: sticky;
    top: 0;
    background: #12151C;
    color: #7D8799;
    text-align: left;
    padding: 3px 8px;
    border-bottom: 1px solid #242936;
    font-size: 10px;
    text-transform: uppercase;
}

.dconn-util-table td {
    padding: 3px 8px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.03);
    color: #C7D0DF;
}

.lvl-ok { color: #2E9E8B; }
.lvl-info { color: #6FA6E0; }
.lvl-warn { color: #D49B4B; }
.lvl-err { color: #D15B5B; }
"""

_UTILITY_JS = """
const _UST = new WeakMap();

export default function (component) {
  const { data, parentElement } = component;
  if (!data || !parentElement) return;

  const prev = _UST.get(parentElement);
  if (prev && prev.cleanup) prev.cleanup();

  const resizer = parentElement.querySelector("#util-resizer");
  const tabsEl = parentElement.querySelector("#util-tabs");
  const filterEl = parentElement.querySelector("#util-filter");
  const countEl = parentElement.querySelector("#util-count");
  const scrollEl = parentElement.querySelector("#util-scroll");
  const tbodyEl = parentElement.querySelector("#util-tbody");

  const tabs = Array.isArray(data.tabs) ? data.tabs : [];
  const defaultH = Number(data.default_height) || 160;
  const persisted = (prev && prev.persisted) ? prev.persisted : {
    activeTab: tabs.length ? tabs[0].id : "",
    filterText: "",
    height: defaultH,
  };

  if (!tabs.some((t) => t.id === persisted.activeTab) && tabs.length) {
    persisted.activeTab = tabs[0].id;
  }
  if (scrollEl) scrollEl.style.height = `${persisted.height}px`;
  if (filterEl) filterEl.value = persisted.filterText || "";

  let resizing = false;
  let startY = 0;
  let startH = persisted.height;

  function renderTabs() {
    if (!tabsEl) return;
    tabsEl.innerHTML = tabs
      .map((t) => {
        const activeCls = t.id === persisted.activeTab ? "is-active" : "";
        return `<button type="button" class="dconn-util-tab ${activeCls}" data-tab-id="${t.id}">${t.label}</button>`;
      })
      .join("");
  }

  function renderRows() {
    if (!tbodyEl) return;
    const active = tabs.find((t) => t.id === persisted.activeTab) || tabs[0];
    const rows = active && Array.isArray(active.rows) ? active.rows : [];
    const q = (persisted.filterText || "").trim().toLowerCase();
    const filtered = rows.filter((r) => {
      if (!q) return true;
      return `${r.source} ${r.level} ${r.message}`.toLowerCase().includes(q);
    });
    if (countEl) countEl.textContent = `${filtered.length}/${rows.length}`;
    if (!filtered.length) {
      tbodyEl.innerHTML = '<tr><td colspan="3" style="color:#7D8799;text-align:center;padding:8px;">No records match filter.</td></tr>';
      return;
    }
    tbodyEl.innerHTML = filtered
      .map((r) => {
        const lvl = String(r.level || "INFO").toUpperCase();
        const cls = lvl === "OK" || lvl === "VALID" ? "lvl-ok" : lvl === "WARN" ? "lvl-warn" : lvl === "ERR" ? "lvl-err" : "lvl-info";
        return `<tr><td>${r.source}</td><td class="${cls}">${lvl}</td><td>${r.message}</td></tr>`;
      })
      .join("");
  }

  function onTabClick(e) {
    const btn = e.target.closest("button[data-tab-id]");
    if (!btn) return;
    persisted.activeTab = btn.dataset.tabId;
    renderTabs();
    renderRows();
  }

  function onFilterInput(e) {
    persisted.filterText = String(e.target.value || "");
    renderRows();
  }

  function onResizerDown(e) {
    e.preventDefault();
    resizing = true;
    startY = e.clientY;
    startH = persisted.height;
    resizer && resizer.classList.add("is-resizing");
  }

  function onWindowMove(e) {
    if (!resizing) return;
    // Dragging top splitter upward increases height, downward decreases height
    const dy = startY - e.clientY;
    const nextH = Math.max(95, Math.min(360, startH + dy));
    persisted.height = nextH;
    if (scrollEl) scrollEl.style.height = `${nextH}px`;
  }

  function onWindowUp() {
    if (!resizing) return;
    resizing = false;
    resizer && resizer.classList.remove("is-resizing");
  }

  function onResizerDblClick() {
    persisted.height = defaultH;
    if (scrollEl) scrollEl.style.height = `${defaultH}px`;
  }

  renderTabs();
  renderRows();

  tabsEl && tabsEl.addEventListener("click", onTabClick);
  filterEl && filterEl.addEventListener("input", onFilterInput);
  resizer && resizer.addEventListener("mousedown", onResizerDown);
  resizer && resizer.addEventListener("dblclick", onResizerDblClick);
  window.addEventListener("mousemove", onWindowMove);
  window.addEventListener("mouseup", onWindowUp);

  function cleanup() {
    tabsEl && tabsEl.removeEventListener("click", onTabClick);
    filterEl && filterEl.removeEventListener("input", onFilterInput);
    resizer && resizer.removeEventListener("mousedown", onResizerDown);
    resizer && resizer.removeEventListener("dblclick", onResizerDblClick);
    window.removeEventListener("mousemove", onWindowMove);
    window.removeEventListener("mouseup", onWindowUp);
  }

  _UST.set(parentElement, { persisted, cleanup });
  return cleanup;
}
"""

_UTILITY_COMPONENT = st.components.v2.component(
    "dconn_utility_console",
    html=_UTILITY_HTML,
    css=_UTILITY_CSS,
    js=_UTILITY_JS,
)


def render_utility_panel(
    tabs: list[dict[str, object]],
    *,
    key: str = "wb_utility_console",
    default_height: int = 160,
) -> None:
    """Render a vertically drag-resizable Level 5 utility console (Diagnostics / Logs)."""
    payload = json.loads(json.dumps({"tabs": tabs, "default_height": default_height}))
    _UTILITY_COMPONENT(key=key, data=payload)
