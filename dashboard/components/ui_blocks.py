"""Reusable compact technical UI blocks for DConn engineering workbench."""

from __future__ import annotations

import html
import streamlit as st

from dashboard.styles.theme_tokens import PALETTE, SCENARIO_METADATA


def render_workbench_header(
    *,
    eyebrow: str,
    title: str,
    subtitle: str,
    pills: list[str] | None = None,
) -> None:
    """Render a compact technical header bar (kept concise for Stage 2-3 pages)."""
    pill_html = ""
    if pills:
        items = "".join(f'<span class="dconn-wb-pill">{html.escape(p)}</span>' for p in pills)
        pill_html = f'<div class="dconn-wb-pills">{items}</div>'

    tooltip_attr = html.escape(subtitle)
    st.html(
        f"""
        <header class="dconn-wb-header" title="{tooltip_attr}">
            <div class="dconn-wb-title-block">
                <span class="dconn-wb-eyebrow">{html.escape(eyebrow)}</span>
                <span style="color:#363E50;">/</span>
                <h1 class="dconn-wb-title">{html.escape(title)}</h1>
            </div>
            {pill_html}
        </header>
        """
    )


def render_telemetry_strip(cells: list[tuple[str, str, str, str]]) -> None:
    """Render a flat segmented technical telemetry bar: (label, value, note, accent_hex)."""
    cards = []
    for label, value, note, accent in cells:
        cards.append(
            f"""
            <div class="dconn-telem-cell" title="{html.escape(note)}">
                <div class="dconn-telem-label">{html.escape(label)}</div>
                <div class="dconn-telem-value" style="color: {html.escape(accent)};">{html.escape(value)}</div>
                <div class="dconn-telem-note">{html.escape(note)}</div>
            </div>
            """
        )
    st.html(f'<div class="dconn-telemetry-strip">{"".join(cards)}</div>')


def render_hero(
    *,
    eyebrow: str,
    title_prefix: str,
    title_highlight: str,
    description: str,
    chips: list[str] | None = None,
) -> None:
    """Compatibility wrapper mapping legacy hero calls to the compact workbench header."""
    render_workbench_header(
        eyebrow=eyebrow,
        title=f"{title_prefix}{title_highlight}",
        subtitle=description,
        pills=chips,
    )


def render_section_header(title: str, description: str = "") -> None:
    """Render a concise uppercase engineering section divider."""
    desc_html = f'<p class="dconn-sec-desc">{html.escape(description)}</p>' if description else ""
    st.html(
        f"""
        <div class="dconn-sec-head">
            <h2 class="dconn-sec-title">{html.escape(title)}</h2>
            {desc_html}
        </div>
        """
    )


def render_kpi_grid(cards: list[tuple[str, str, str, str]]) -> None:
    """Compatibility wrapper rendering metrics as a flat telemetry strip."""
    render_telemetry_strip(cards)


def render_scenario_cards(scenarios: list[str] | None = None) -> None:
    """Render compact B0-B3 protocol rule rows with left accent indicators."""
    codes = scenarios or list(SCENARIO_METADATA.keys())
    cols = st.columns(len(codes))
    for col, code in zip(cols, codes):
        meta = SCENARIO_METADATA.get(
            code,
            {
                "code": code,
                "name": code,
                "accent": PALETTE["blue"],
                "summary": "Configured experimental scenario.",
            },
        )
        with col:
            accent = html.escape(str(meta["accent"]))
            st.html(
                f"""
                <div class="dconn-scenario-card" style="border-left-color: {accent};">
                    <div class="dconn-scenario-code" style="color: {accent};">
                        {html.escape(str(meta['code']))} · {html.escape(str(meta['name']))}
                    </div>
                    <div class="dconn-scenario-body">{html.escape(str(meta['summary']))}</div>
                </div>
                """
            )


def render_limitation_callout(title: str, items: list[str]) -> None:
    """Render an explicit technical constraint / limitation block."""
    list_items = "".join(f"<li>{html.escape(item)}</li>" for item in items)
    st.html(
        f"""
        <div class="dconn-limitation-box">
            <div class="dconn-limitation-title">{html.escape(title)}</div>
            <ul style="margin: 0; padding-left: 18px;">{list_items}</ul>
        </div>
        """
    )
