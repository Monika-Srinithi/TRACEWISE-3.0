import React from "react";

interface SparkChartProps {
  title: string;
  unit: string;
  values: Array<number | null>;
  color?: string;
}

export const SparkChart: React.FC<SparkChartProps> = ({
  title,
  unit,
  values,
  color = "#16284C",
}) => {
  const valid = values.filter((v): v is number => v !== null && Number.isFinite(v));
  const latest = values.length > 0 ? values[values.length - 1] : null;
  const max = valid.length > 0 ? Math.max(...valid, 1) : 1;
  const min = valid.length > 0 ? Math.min(...valid, 0) : 0;
  const span = Math.max(max - min, 1e-6);

  const width = 320;
  const height = 84;
  const pad = 8;

  const coords = values
    .map((v, idx) => {
      if (v === null || !Number.isFinite(v)) return null;
      const x =
        values.length <= 1
          ? width / 2
          : pad + (idx / (values.length - 1)) * (width - 2 * pad);
      const y = height - pad - ((v - min) / span) * (height - 2 * pad);
      return { x, y };
    })
    .filter((p): p is { x: number; y: number } => p !== null);

  const linePoints = coords.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
  const areaPoints =
    coords.length >= 2
      ? `${coords[0].x.toFixed(1)},${height - pad} ${linePoints} ${coords[coords.length - 1].x.toFixed(1)},${height - pad}`
      : "";
  const gradId = `spark-grad-${title.replace(/[^a-zA-Z0-9]/g, "")}`;

  return (
    <div className="card" style={{ padding: "14px 16px" }}>
      <div className="card-header" style={{ marginBottom: 8 }}>
        <span className="kpi-label">{title}</span>
        <span className="mono" style={{ fontWeight: 700, color: "var(--navy-800)" }}>
          {latest === null ? (
            <span className="badge badge-warn">MISSING</span>
          ) : (
            `${latest.toFixed(2)} ${unit}`
          )}
        </span>
      </div>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        style={{
          width: "100%",
          height: 84,
          display: "block",
          background: "var(--cream-200)",
          border: "1px solid var(--cream-300)",
          borderRadius: 7,
        }}
      >
        <defs>
          <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={color} stopOpacity="0.28" />
            <stop offset="100%" stopColor={color} stopOpacity="0.02" />
          </linearGradient>
        </defs>
        {/* Subtle horizontal reference gridlines */}
        <line x1={pad} y1={height / 2} x2={width - pad} y2={height / 2} stroke="#CFC4AD" strokeWidth="0.9" strokeDasharray="3 3" />
        {linePoints ? (
          <>
            {areaPoints && <polygon fill={`url(#${gradId})`} points={areaPoints} />}
            <polyline
              fill="none"
              stroke={color}
              strokeWidth="2.2"
              strokeLinejoin="round"
              strokeLinecap="round"
              points={linePoints}
            />
            {coords.length > 0 && (
              <circle
                cx={coords[coords.length - 1].x}
                cy={coords[coords.length - 1].y}
                r="3.2"
                fill="#FFB547"
                stroke="#16284C"
                strokeWidth="1.4"
              />
            )}
          </>
        ) : (
          <text x="50%" y="50%" textAnchor="middle" fill="#63789F" fontSize="11">
            Awaiting telemetry samples
          </text>
        )}
      </svg>
      <div
        className="mono"
        style={{ display: "flex", justifyContent: "space-between", fontSize: 10.5, color: "var(--navy-400)", marginTop: 6 }}
      >
        <span>min {valid.length ? min.toFixed(1) : "—"}</span>
        <span>max {valid.length ? max.toFixed(1) : "—"}</span>
      </div>
    </div>
  );
};
