import { useState } from "react";

export interface BarSeriesItem {
  label: string;
  values: { key: string; label: string; value: number | null; color: string }[];
}

export function GroupedBarChart({
  title,
  subtitle,
  items,
  maxValue = 1,
  unit = "",
  height = 200,
}: {
  title: string;
  subtitle?: string;
  items: BarSeriesItem[];
  maxValue?: number;
  unit?: string;
  height?: number;
}) {
  const [hovered, setHovered] = useState<{
    group: string;
    series: string;
    value: number;
  } | null>(null);

  const width = 560;
  const padL = 44;
  const padR = 14;
  const padT = 18;
  const padB = 34;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const computedMax = Math.max(
    maxValue,
    ...items.flatMap((it) => it.values.map((v) => v.value ?? 0)),
    0.0001,
  );
  const yTicks = [0, 0.25, 0.5, 0.75, 1].map((frac) => frac * computedMax);

  const legendEntries =
    items[0]?.values.map((v) => ({ key: v.key, label: v.label, color: v.color })) ?? [];

  const groupW = items.length > 0 ? plotW / items.length : plotW;

  return (
    <div className="wb-chart-card">
      <div className="wb-chart-head">
        <div>
          <div className="wb-chart-title">{title}</div>
          {subtitle ? <div className="wb-chart-sub">{subtitle}</div> : null}
        </div>
        <div className="wb-chart-legend">
          {legendEntries.map((entry) => (
            <span key={entry.key} className="wb-legend-item">
              <span className="wb-legend-swatch" style={{ background: entry.color }} />
              <span>{entry.label}</span>
            </span>
          ))}
        </div>
      </div>

      <div className="wb-chart-svg-wrap" onMouseLeave={() => setHovered(null)}>
        {hovered ? (
          <div className="wb-chart-readout mono" aria-live="polite">
            {hovered.group} · {hovered.series}:{" "}
            <strong>
              {hovered.value.toFixed(4)}
              {unit}
            </strong>
          </div>
        ) : null}

        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="wb-svg-chart"
          role="img"
          aria-label={title}
        >
          {yTicks.map((tick, i) => {
            const y = padT + plotH - (tick / computedMax) * plotH;
            return (
              <g key={i}>
                <line
                  x1={padL}
                  y1={y}
                  x2={width - padR}
                  y2={y}
                  stroke="#252b36"
                  strokeDasharray={i === 0 ? undefined : "2 3"}
                />
                <text
                  x={padL - 6}
                  y={y + 3}
                  textAnchor="end"
                  fill="#707989"
                  fontSize="9.5"
                  fontFamily="IBM Plex Mono, monospace"
                >
                  {computedMax <= 1.05 ? tick.toFixed(2) : tick.toFixed(1)}
                </text>
              </g>
            );
          })}

          {items.map((group, gIdx) => {
            const gx = padL + gIdx * groupW;
            const barCount = Math.max(1, group.values.length);
            const innerPad = Math.min(18, groupW * 0.16);
            const availW = Math.max(8, groupW - innerPad * 2);
            const barGap = 3;
            const barW = Math.max(
              4,
              Math.min(24, (availW - barGap * (barCount - 1)) / barCount),
            );
            const totalBarsW = barCount * barW + (barCount - 1) * barGap;
            const startX = gx + (groupW - totalBarsW) / 2;

            return (
              <g key={group.label}>
                {group.values.map((v, vIdx) => {
                  const rawVal = v.value;
                  const val = rawVal ?? 0;
                  const barH = rawVal === null ? 0 : Math.max(1.5, (val / computedMax) * plotH);
                  const bx = startX + vIdx * (barW + barGap);
                  const by = padT + plotH - barH;
                  const isHovered =
                    hovered?.group === group.label && hovered?.series === v.label;
                  return (
                    <rect
                      key={v.key}
                      x={bx}
                      y={by}
                      width={barW}
                      height={barH}
                      fill={v.color}
                      fillOpacity={isHovered ? 1 : 0.86}
                      rx={1}
                      onMouseEnter={() =>
                        rawVal !== null &&
                        setHovered({ group: group.label, series: v.label, value: rawVal })
                      }
                    >
                      <title>
                        {`${group.label} · ${v.label}: ${rawVal === null ? "N/A" : rawVal}`}
                      </title>
                    </rect>
                  );
                })}
                <text
                  x={gx + groupW / 2}
                  y={height - 10}
                  textAnchor="middle"
                  fill="#9aa3b2"
                  fontSize="10"
                  fontFamily="IBM Plex Mono, monospace"
                >
                  {group.label}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}

export interface LineSeries {
  key: string;
  label: string;
  color: string;
  dashed?: boolean;
  points: { x: number; xLabel?: string; y: number }[];
}

export function MultiLineChart({
  title,
  subtitle,
  series,
  xAxisLabel,
  yMax = 1.0,
  height = 200,
}: {
  title: string;
  subtitle?: string;
  series: LineSeries[];
  xAxisLabel?: string;
  yMax?: number;
  height?: number;
}) {
  const [hoveredPt, setHoveredPt] = useState<{
    seriesLabel: string;
    xLabel: string;
    y: number;
  } | null>(null);

  const width = 560;
  const padL = 44;
  const padR = 16;
  const padT = 18;
  const padB = 34;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const allX = Array.from(new Set(series.flatMap((s) => s.points.map((p) => p.x)))).sort(
    (a, b) => a - b,
  );
  const minX = allX[0] ?? 0;
  const maxX = allX[allX.length - 1] ?? 1;
  const spanX = Math.max(1, maxX - minX);

  const xPos = (x: number) =>
    allX.length <= 1 ? padL + plotW / 2 : padL + ((x - minX) / spanX) * plotW;

  const yTicks = [0, 0.25, 0.5, 0.75, 1].map((f) => f * yMax);

  return (
    <div className="wb-chart-card">
      <div className="wb-chart-head">
        <div>
          <div className="wb-chart-title">{title}</div>
          {subtitle ? <div className="wb-chart-sub">{subtitle}</div> : null}
        </div>
        <div className="wb-chart-legend">
          {series.map((s) => (
            <span key={s.key} className="wb-legend-item">
              <span
                className="wb-legend-swatch"
                style={{
                  background: s.color,
                  borderBottom: s.dashed ? `1px dashed ${s.color}` : undefined,
                }}
              />
              <span>{s.label}</span>
            </span>
          ))}
        </div>
      </div>

      <div className="wb-chart-svg-wrap" onMouseLeave={() => setHoveredPt(null)}>
        {hoveredPt ? (
          <div className="wb-chart-readout mono" aria-live="polite">
            {hoveredPt.seriesLabel} @ {hoveredPt.xLabel}:{" "}
            <strong>{hoveredPt.y.toFixed(4)}</strong>
          </div>
        ) : null}

        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="wb-svg-chart"
          role="img"
          aria-label={title}
        >
          {yTicks.map((tick, idx) => {
            const y = padT + plotH - (tick / yMax) * plotH;
            return (
              <g key={idx}>
                <line
                  x1={padL}
                  y1={y}
                  x2={width - padR}
                  y2={y}
                  stroke="#252b36"
                  strokeDasharray={idx === 0 ? undefined : "2 3"}
                />
                <text
                  x={padL - 6}
                  y={y + 3}
                  textAnchor="end"
                  fill="#707989"
                  fontSize="9.5"
                  fontFamily="IBM Plex Mono, monospace"
                >
                  {tick.toFixed(2)}
                </text>
              </g>
            );
          })}

          {allX.map((xv) => {
            const label =
              series.flatMap((s) => s.points).find((p) => p.x === xv)?.xLabel ?? String(xv);
            return (
              <text
                key={xv}
                x={xPos(xv)}
                y={height - 12}
                textAnchor="middle"
                fill="#9aa3b2"
                fontSize="9.5"
                fontFamily="IBM Plex Mono, monospace"
              >
                {label}
              </text>
            );
          })}

          {xAxisLabel ? (
            <text
              x={width / 2}
              y={height - 2}
              textAnchor="middle"
              fill="#707989"
              fontSize="8.5"
              fontFamily="IBM Plex Mono, monospace"
            >
              {xAxisLabel}
            </text>
          ) : null}

          {series.map((s) => {
            const ordered = [...s.points].sort((a, b) => a.x - b.x);
            if (ordered.length === 0) return null;
            const d = ordered
              .map((p, idx) => {
                const px = xPos(p.x);
                const py = padT + plotH - (Math.min(yMax, Math.max(0, p.y)) / yMax) * plotH;
                return `${idx === 0 ? "M" : "L"} ${px.toFixed(1)} ${py.toFixed(1)}`;
              })
              .join(" ");
            return (
              <g key={s.key}>
                {ordered.length > 1 ? (
                  <path
                    d={d}
                    fill="none"
                    stroke={s.color}
                    strokeWidth={1.7}
                    strokeDasharray={s.dashed ? "4 3" : undefined}
                  />
                ) : null}
                {ordered.map((p) => {
                  const px = xPos(p.x);
                  const py = padT + plotH - (Math.min(yMax, Math.max(0, p.y)) / yMax) * plotH;
                  const xLabel = p.xLabel ?? String(p.x);
                  return (
                    <circle
                      key={`${s.key}-${p.x}`}
                      cx={px}
                      cy={py}
                      r={3.2}
                      fill={s.color}
                      stroke="#0e1014"
                      strokeWidth={1}
                      onMouseEnter={() =>
                        setHoveredPt({ seriesLabel: s.label, xLabel, y: p.y })
                      }
                    >
                      <title>{`${s.label} (${xLabel}): ${p.y}`}</title>
                    </circle>
                  );
                })}
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}
