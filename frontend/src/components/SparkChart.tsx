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
  color = "#1d4ed8",
}) => {
  const valid = values.filter((v): v is number => v !== null && Number.isFinite(v));
  const latest = values.length > 0 ? values[values.length - 1] : null;
  const max = valid.length > 0 ? Math.max(...valid, 1) : 1;
  const min = valid.length > 0 ? Math.min(...valid, 0) : 0;
  const span = Math.max(max - min, 1e-6);

  const width = 320;
  const height = 76;
  const pad = 6;

  const points = values
    .map((v, idx) => {
      if (v === null || !Number.isFinite(v)) return null;
      const x =
        values.length <= 1
          ? width / 2
          : pad + (idx / (values.length - 1)) * (width - 2 * pad);
      const y = height - pad - ((v - min) / span) * (height - 2 * pad);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .filter((p): p is string => p !== null)
    .join(" ");

  return (
    <div className="card">
      <div className="card-header" style={{ marginBottom: 6 }}>
        <span className="kpi-label">{title}</span>
        <span className="mono" style={{ fontWeight: 700 }}>
          {latest === null ? (
            <span className="badge badge-warn">MISSING</span>
          ) : (
            `${latest.toFixed(2)} ${unit}`
          )}
        </span>
      </div>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        style={{ width: "100%", height: 76, display: "block", background: "#f8fafc", borderRadius: 6 }}
      >
        {points ? (
          <polyline
            fill="none"
            stroke={color}
            strokeWidth="2.2"
            strokeLinejoin="round"
            strokeLinecap="round"
            points={points}
          />
        ) : (
          <text x="50%" y="50%" textAnchor="middle" fill="#64748b" fontSize="11">
            Awaiting telemetry samples
          </text>
        )}
      </svg>
    </div>
  );
};
