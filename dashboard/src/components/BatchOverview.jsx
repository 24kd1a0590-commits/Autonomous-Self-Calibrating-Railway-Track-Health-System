import React, { useMemo } from 'react';
import { 
  PieChart, Pie, Cell, Tooltip as RechartsTooltip, ResponsiveContainer, BarChart, Bar, XAxis, YAxis, CartesianGrid
} from 'recharts';
import { riskDistribution, conditionDistribution } from '../data/inspectionData';
import Tooltip from './Tooltip';

const CONDITION_ORDER = ['EXCELLENT', 'GOOD', 'MODERATE', 'POOR', 'CRITICAL'];
const RISK_ORDER = [
  { key: 'LOW', color: '#1f5e3b' },
  { key: 'MEDIUM', color: '#c47a0a' },
  { key: 'HIGH', color: '#c2592b' },
  { key: 'CRITICAL', color: '#a93226' },
];

export default function BatchOverview({ summary = null, totalCount = 0, backendOnline = false }) {
  const useLiveStats = Boolean(backendOnline && summary && totalCount > 0);

  const activeConditionData = useMemo(() => {
    if (!useLiveStats) return conditionDistribution;
    const counts = summary.condition_counts || {};
    return CONDITION_ORDER
      .map((name) => ({ name, value: Number(counts[name] || 0) }))
      .filter((entry) => entry.value > 0 || entry.name === 'GOOD' || entry.name === 'CRITICAL');
  }, [useLiveStats, summary]);

  const activeRiskData = useMemo(() => {
    if (!useLiveStats) return riskDistribution;
    const counts = summary.risk_counts || {};
    return RISK_ORDER
      .map(({ key, color }) => ({ name: key, value: Number(counts[key] || 0), color }))
      .filter((entry) => entry.value > 0);
  }, [useLiveStats, summary]);

  return (
    <div className="panel visual-batch-analytics-panel">
      <div className="panel-micro-title flex-between">
        <span className="flex-center-gap">
          BATCH INSPECTION ANALYTICS
          <Tooltip text={useLiveStats
            ? `Aggregate statistical distribution across ${totalCount} persisted inspections.`
            : "Aggregate statistical distribution across the 85-image inspection dataset."} />
        </span>
        <span className="analytics-dataset-tag font-mono">
          {useLiveStats ? `PERSISTED: ${totalCount} RUNS` : 'DATASET: 85 FRAMES'}
        </span>
      </div>

      <div className="two-charts-grid">
        {/* 1. Track condition distribution */}
        <div className="chart-card">
          <span className="chart-card-title">TRACK CONDITION DISTRIBUTION</span>
          <div className="chart-container">
            <ResponsiveContainer width="100%" height={180}>
              <BarChart data={activeConditionData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2dcd0" />
                <XAxis dataKey="name" stroke="#757e78" tick={{ fontSize: 10 }} />
                <YAxis stroke="#757e78" tick={{ fontSize: 10 }} />
                <RechartsTooltip contentStyle={{ backgroundColor: "#ffffff", borderColor: "#ddd6c8", color: "#1d2420", fontSize: "12px" }} />
                <Bar dataKey="value" fill="#2e6089" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* 2. Risk distribution */}
        <div className="chart-card">
          <span className="chart-card-title">RISK LEVEL DISTRIBUTION</span>
          <div className="chart-container pie-flex">
            <ResponsiveContainer width="100%" height={180}>
              <PieChart>
                <Pie
                  data={activeRiskData}
                  cx="50%"
                  cy="50%"
                  innerRadius={45}
                  outerRadius={70}
                  paddingAngle={4}
                  dataKey="value"
                >
                  {activeRiskData.map((entry, index) => (
                    <Cell key={`cell-${index}`} fill={entry.color} />
                  ))}
                </Pie>
                <RechartsTooltip contentStyle={{ backgroundColor: "#ffffff", borderColor: "#ddd6c8", color: "#1d2420", fontSize: "12px" }} />
              </PieChart>
            </ResponsiveContainer>

            <div className="compact-pie-legend">
              {activeRiskData.map((item, idx) => (
                <div key={idx} className="legend-item">
                  <span className="legend-dot" style={{ backgroundColor: item.color }}></span>
                  <span className="legend-label">{item.name}</span>
                  <span className="legend-count font-mono">{item.value}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
