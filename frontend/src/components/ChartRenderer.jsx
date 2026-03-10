/**
 * components/ChartRenderer.jsx
 * -----------------------------
 * WHY THIS FILE EXISTS:
 *   The analytics agent returns a chart_config dict specifying what chart to show.
 *   This component renders it using Recharts.
 *
 *   Supported chart types:
 *     - line        → LineChart (time series trends)
 *     - multi_line  → LineChart with multiple series
 *     - bar         → BarChart (category comparison)
 *     - grouped_bar → BarChart with multiple bars per category
 *     - pie         → PieChart (proportional breakdown)
 *     - metric      → Single big number card
 *     - table       → Paginated data table
 *
 *   WHY RECHARTS?
 *     Built for React, SVG-based (scales perfectly), composable API.
 *     The chart config from the backend maps directly to Recharts props.
 */

import {
  LineChart, Line, BarChart, Bar, PieChart, Pie, Cell,
  XAxis, YAxis, CartesianGrid, Tooltip, Legend,
  ResponsiveContainer
} from 'recharts'
import { useState } from 'react'

// Color palette for multi-series charts
const COLORS = ['#10b981', '#3b82f6', '#f59e0b', '#ef4444', '#8b5cf6', '#06b6d4']

const formatValue = (v) => {
  if (v === null || v === undefined) return 'N/A'
  if (typeof v === 'number') {
    if (v >= 1_000_000) return `${(v/1_000_000).toFixed(1)}M`
    if (v >= 1_000) return `${(v/1_000).toFixed(1)}K`
    return v.toFixed(v % 1 !== 0 ? 2 : 0)
  }
  // Trim long ISO dates to just the date part
  if (typeof v === 'string' && v.match(/^\d{4}-\d{2}-\d{2}/)) return v.slice(0, 7)
  return String(v)
}

export default function ChartRenderer({ config, data }) {
  if (!config || !data || data.length === 0) {
    return <div className="text-center text-gray-500 py-8 text-sm">No data to display</div>
  }

  const { type } = config

  if (type === 'metric') return <MetricChart config={config} data={data} />
  if (type === 'line')   return <SingleLineChart config={config} data={data} />
  if (type === 'multi_line') return <MultiLineChart config={config} data={data} />
  if (type === 'bar')    return <SingleBarChart config={config} data={data} />
  if (type === 'grouped_bar') return <GroupedBarChart config={config} data={data} />
  if (type === 'pie')    return <PieDonut config={config} data={data} />
  return <DataTable data={data} />
}

// ── Metric (single big number) ──────────────────────────────────────────────
function MetricChart({ config, data }) {
  const value = data[0]?.[config.value_col]
  return (
    <div className="flex flex-col items-center justify-center py-10">
      <p className="text-5xl font-bold text-white">{formatValue(value)}</p>
      <p className="text-gray-400 text-sm mt-2">{config.title}</p>
    </div>
  )
}

// ── Line Chart ───────────────────────────────────────────────────────────────
function SingleLineChart({ config, data }) {
  return (
    <ResponsiveContainer width="100%" height={280}>
      <LineChart data={data} margin={{ top: 5, right: 20, left: 10, bottom: 5 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
        <XAxis dataKey={config.x_col} tick={{ fill: '#6b7280', fontSize: 11 }}
          tickFormatter={formatValue} />
        <YAxis tick={{ fill: '#6b7280', fontSize: 11 }} tickFormatter={formatValue} />
        <Tooltip
          contentStyle={{ background: '#111827', border: '1px solid #374151', borderRadius: '8px' }}
          labelStyle={{ color: '#9ca3af' }}
          formatter={(v) => [formatValue(v), config.y_label || config.y_col]}
        />
        <Line type="monotone" dataKey={config.y_col}
          stroke="#10b981" strokeWidth={2} dot={false} activeDot={{ r: 4 }} />
      </LineChart>
    </ResponsiveContainer>
  )
}

// ── Multi-line Chart ─────────────────────────────────────────────────────────
function MultiLineChart({ config, data }) {
  const yCols = config.y_cols || []
  return (
    <ResponsiveContainer width="100%" height={280}>
      <LineChart data={data} margin={{ top: 5, right: 20, left: 10, bottom: 5 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
        <XAxis dataKey={config.x_col} tick={{ fill: '#6b7280', fontSize: 11 }} tickFormatter={formatValue} />
        <YAxis tick={{ fill: '#6b7280', fontSize: 11 }} tickFormatter={formatValue} />
        <Tooltip contentStyle={{ background: '#111827', border: '1px solid #374151', borderRadius: '8px' }}
          labelStyle={{ color: '#9ca3af' }} formatter={(v, n) => [formatValue(v), n]} />
        <Legend wrapperStyle={{ fontSize: '11px', color: '#9ca3af' }} />
        {yCols.map((col, i) => (
          <Line key={col} type="monotone" dataKey={col}
            stroke={COLORS[i % COLORS.length]} strokeWidth={2} dot={false} />
        ))}
      </LineChart>
    </ResponsiveContainer>
  )
}

// ── Bar Chart ────────────────────────────────────────────────────────────────
function SingleBarChart({ config, data }) {
  return (
    <ResponsiveContainer width="100%" height={280}>
      <BarChart data={data} margin={{ top: 5, right: 20, left: 10, bottom: 40 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
        <XAxis dataKey={config.x_col} tick={{ fill: '#6b7280', fontSize: 10 }}
          angle={-30} textAnchor="end" interval={0} />
        <YAxis tick={{ fill: '#6b7280', fontSize: 11 }} tickFormatter={formatValue} />
        <Tooltip contentStyle={{ background: '#111827', border: '1px solid #374151', borderRadius: '8px' }}
          labelStyle={{ color: '#9ca3af' }} formatter={(v) => [formatValue(v), config.y_label || config.y_col]} />
        <Bar dataKey={config.y_col} fill="#10b981" radius={[3, 3, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  )
}

// ── Grouped Bar ──────────────────────────────────────────────────────────────
function GroupedBarChart({ config, data }) {
  const yCols = config.y_cols || []
  return (
    <ResponsiveContainer width="100%" height={280}>
      <BarChart data={data} margin={{ top: 5, right: 20, left: 10, bottom: 40 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
        <XAxis dataKey={config.x_col} tick={{ fill: '#6b7280', fontSize: 10 }}
          angle={-30} textAnchor="end" interval={0} />
        <YAxis tick={{ fill: '#6b7280', fontSize: 11 }} tickFormatter={formatValue} />
        <Tooltip contentStyle={{ background: '#111827', border: '1px solid #374151', borderRadius: '8px' }}
          labelStyle={{ color: '#9ca3af' }} formatter={(v, n) => [formatValue(v), n]} />
        <Legend wrapperStyle={{ fontSize: '11px', color: '#9ca3af' }} />
        {yCols.map((col, i) => (
          <Bar key={col} dataKey={col} fill={COLORS[i % COLORS.length]} radius={[3, 3, 0, 0]} />
        ))}
      </BarChart>
    </ResponsiveContainer>
  )
}

// ── Pie / Donut ──────────────────────────────────────────────────────────────
function PieDonut({ config, data }) {
  return (
    <ResponsiveContainer width="100%" height={280}>
      <PieChart>
        <Pie
          data={data}
          dataKey={config.value_col}
          nameKey={config.name_col}
          cx="50%" cy="50%"
          innerRadius={60} outerRadius={100}
          paddingAngle={2}
          label={({ name, percent }) => `${name} ${(percent * 100).toFixed(0)}%`}
          labelLine={false}
        >
          {data.map((_, i) => (
            <Cell key={i} fill={COLORS[i % COLORS.length]} />
          ))}
        </Pie>
        <Tooltip contentStyle={{ background: '#111827', border: '1px solid #374151', borderRadius: '8px' }}
          formatter={(v) => [formatValue(v)]} />
        <Legend wrapperStyle={{ fontSize: '11px', color: '#9ca3af' }} />
      </PieChart>
    </ResponsiveContainer>
  )
}

// ── Data Table ───────────────────────────────────────────────────────────────
function DataTable({ data }) {
  const [page, setPage] = useState(0)
  const PAGE_SIZE = 10
  const cols = Object.keys(data[0] || {})
  const pageData = data.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE)
  const totalPages = Math.ceil(data.length / PAGE_SIZE)

  return (
    <div>
      <div className="overflow-x-auto rounded-lg border border-gray-800">
        <table className="w-full text-xs">
          <thead>
            <tr className="bg-gray-800/50">
              {cols.map(col => (
                <th key={col} className="px-3 py-2 text-left text-gray-400 font-medium whitespace-nowrap">
                  {col}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {pageData.map((row, i) => (
              <tr key={i} className="border-t border-gray-800/50 hover:bg-gray-800/30">
                {cols.map(col => (
                  <td key={col} className="px-3 py-2 text-gray-300 font-mono">
                    {formatValue(row[col])}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {totalPages > 1 && (
        <div className="flex items-center justify-between mt-2 text-xs text-gray-500">
          <span>{data.length} rows total</span>
          <div className="flex gap-2">
            <button onClick={() => setPage(p => Math.max(0, p - 1))} disabled={page === 0}
              className="px-2 py-1 rounded bg-gray-800 disabled:opacity-40">←</button>
            <span>{page + 1} / {totalPages}</span>
            <button onClick={() => setPage(p => Math.min(totalPages - 1, p + 1))} disabled={page >= totalPages - 1}
              className="px-2 py-1 rounded bg-gray-800 disabled:opacity-40">→</button>
          </div>
        </div>
      )}
    </div>
  )
}
