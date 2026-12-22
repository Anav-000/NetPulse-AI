import { useMemo } from 'react'
import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { NetworkHistoryPoint } from '../../types/api'
import { NOC_TOOLTIP_STYLE, formatNum } from '../../utils/format'
import { EmptyState, Panel } from '../ui/Primitives'

export function LiveTelemetryCharts({ points }: { points: NetworkHistoryPoint[] }) {
  const chartData = useMemo(
    () =>
      points.map((p) => ({
        tick: `T${p.tick}`,
        demand: p.total_native_demand,
        served: p.total_served_users,
        unserved: p.total_unserved_users,
        latency: p.avg_latency_ms,
        loss: p.avg_packet_loss_pct,
        utilPct: Number((p.avg_utilization * 100).toFixed(1)),
      })),
    [points],
  )

  const hasUnservedGap = useMemo(
    () => points.some((p) => p.total_unserved_users > 0),
    [points],
  )

  if (points.length === 0) {
    return (
      <Panel compact title="Live Telemetry Trends" subtitle="Network-wide synthetic time series">
        <EmptyState
          title="Awaiting telemetry history"
          description="Live charts populate automatically as ticks arrive from the simulation stream."
        />
      </Panel>
    )
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
      <Panel
        compact
        title="Demand vs Served Customers"
        subtitle="Exact offered customer demand vs carried users (synthetic model)"
      >
        <div className="h-60 w-full min-w-0">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={chartData} margin={{ top: 10, right: 12, left: 4, bottom: 2 }}>
              <CartesianGrid stroke="#1d2a3f" strokeDasharray="3 3" vertical={false} />
              <XAxis
                dataKey="tick"
                stroke="#70829a"
                fontSize={10}
                tickLine={false}
                minTickGap={22}
              />
              <YAxis
                stroke="#70829a"
                fontSize={10}
                tickLine={false}
                axisLine={false}
                width={52}
                tickFormatter={(v: number) => formatNum(v)}
              />
              <Tooltip
                contentStyle={NOC_TOOLTIP_STYLE}
                labelStyle={{ color: '#a3b1c6', fontFamily: 'monospace', marginBottom: 4 }}
                formatter={(val, name) => [
                  typeof val === 'number' ? formatNum(val) : String(val ?? 'N/A'),
                  String(name ?? ''),
                ]}
              />
              <Legend wrapperStyle={{ fontSize: 11, paddingTop: 6 }} />
              <Area
                type="monotone"
                dataKey="demand"
                name="Native Demand"
                stroke="#22d3ee"
                fill="rgba(34, 211, 238, 0.14)"
                strokeWidth={2}
                isAnimationActive={false}
              />
              <Area
                type="monotone"
                dataKey="served"
                name="Served Users"
                stroke="#10b981"
                fill="rgba(16, 185, 129, 0.16)"
                strokeWidth={2}
                isAnimationActive={false}
              />
              {hasUnservedGap && (
                <Area
                  type="monotone"
                  dataKey="unserved"
                  name="Unserved Gap"
                  stroke="#ef4444"
                  fill="rgba(239, 68, 68, 0.22)"
                  strokeWidth={1.6}
                  strokeDasharray="4 3"
                  isAnimationActive={false}
                />
              )}
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </Panel>

      <Panel
        compact
        title="Latency & Packet Loss Trends"
        subtitle="Active-tower mean latency (ms) and packet loss (%) — outages excluded"
      >
        <div className="h-60 w-full min-w-0">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={chartData} margin={{ top: 10, right: 8, left: 0, bottom: 2 }}>
              <CartesianGrid stroke="#1d2a3f" strokeDasharray="3 3" vertical={false} />
              <XAxis
                dataKey="tick"
                stroke="#70829a"
                fontSize={10}
                tickLine={false}
                minTickGap={22}
              />
              <YAxis
                yAxisId="lat"
                stroke="#f59e0b"
                fontSize={10}
                tickLine={false}
                axisLine={false}
                width={44}
                unit="ms"
              />
              <YAxis
                yAxisId="loss"
                orientation="right"
                stroke="#ef4444"
                fontSize={10}
                tickLine={false}
                axisLine={false}
                width={42}
                unit="%"
              />
              <Tooltip
                contentStyle={NOC_TOOLTIP_STYLE}
                labelStyle={{ color: '#a3b1c6', fontFamily: 'monospace', marginBottom: 4 }}
                formatter={(val, name) => {
                  if (val === null || val === undefined) return ['N/A', String(name ?? '')]
                  const num = Number(val)
                  if (String(name).includes('Latency')) return [`${num.toFixed(1)} ms`, String(name)]
                  return [`${num.toFixed(2)}%`, String(name)]
                }}
              />
              <Legend wrapperStyle={{ fontSize: 11, paddingTop: 6 }} />
              <Line
                yAxisId="lat"
                type="monotone"
                dataKey="latency"
                name="Avg Latency (ms)"
                stroke="#f59e0b"
                strokeWidth={2}
                dot={false}
                connectNulls={false}
                isAnimationActive={false}
              />
              <Line
                yAxisId="loss"
                type="monotone"
                dataKey="loss"
                name="Avg Loss (%)"
                stroke="#ef4444"
                strokeWidth={2}
                dot={false}
                connectNulls={false}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </Panel>
    </div>
  )
}
