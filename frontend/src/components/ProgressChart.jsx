import React from 'react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  Cell,
} from 'recharts';

export default function ProgressChart({ data, height = 260 }) {
  if (!data || data.length === 0) {
    return (
      <div className="flex h-48 items-center justify-center rounded-xl border border-dashed border-slate-200 text-sm text-slate-400">
        Complete a diagnostic quiz to visualize topic accuracy.
      </div>
    );
  }

  const getBarColor = (status) => {
    if (status === 'weak') return '#ef4444';
    if (status === 'medium') return '#eab308';
    if (status === 'strong') return '#22c55e';
    return '#94a3b8';
  };

  return (
    <div style={{ width: '100%', height }}>
      <ResponsiveContainer>
        <BarChart data={data} margin={{ top: 10, right: 16, left: -10, bottom: 16 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
          <XAxis
            dataKey="topic_name"
            tick={{ fontSize: 11, fill: '#475569' }}
            interval={0}
            angle={-12}
            textAnchor="end"
            height={50}
          />
          <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: '#64748b' }} unit="%" />
          <Tooltip
            formatter={(val, _name, props) => [
              props?.payload?.assessed ? `${val}%` : 'Not Assessed',
              'Accuracy',
            ]}
            contentStyle={{
              borderRadius: '12px',
              border: '1px solid #e2e8f0',
              boxShadow: '0 4px 12px rgba(15,23,42,0.08)',
              fontSize: '12px',
            }}
          />
          <Bar dataKey="accuracy_pct" radius={[6, 6, 0, 0]} maxBarSize={44}>
            {data.map((entry, idx) => (
              <Cell key={idx} fill={getBarColor(entry.status)} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
