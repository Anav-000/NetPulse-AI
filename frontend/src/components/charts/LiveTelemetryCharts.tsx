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
import { EmptyState, Panel } from '../ui/Primitives'

export function LiveTelemetryCharts({ points }: { points: NetworkHistoryPoint[] }) {
  if (points.length === 0) {
    return (
      <Panel title="Live Telemetry Trends" subtitle="Network-wide synthetic time series">
        <EmptyState
          title="Awaiting telemetry history"
          description="Live charts populate automatically as ticks arrive from the simulation stream."
        />
      </Panel>
    )
  }

  const chartData = points.map((p) => ({
    tick: `T${p.tick}`,
    demand: p.total_native_demand,
    served: p.total_served_users,
    unserved: p.total_unserved_users,
    latency: p.avg_latency_ms,
    loss: p.avg_packet_loss_pct,
    utilPct: Number((p.avg_utilization * 100).toFixed(1)),
  }))

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
      <Panel
        title="Demand vs Served Customers"
        subtitle="Exact offered demand vs actually carried users (synthetic)"
      >
        <div className="h-56 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={chartData} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
              <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
              <XAxis dataKey="tick" stroke="#64748b" fontSize={11} />
              <YAxis stroke="#64748b" fontSize={11} width={52} />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#0f1623',
                  borderColor: '#324461',
                  fontSize: 12,
                  color: '#f1f5f9',
                }}
              />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Area
                type="monotone"
                dataKey="demand"
                name="Native Demand"
                stroke="#38bdf8"
                fill="rgba(56,189,248,0.12)"
                strokeWidth={1.8}
                isAnimationActive={false}
              />
              <Area
                type="monotone"
                dataKey="served"
                name="Served Users"
                stroke="#10b981"
                fill="rgba(16,185,129,0.14)"
                strokeWidth={1.8}
                isAnimationActive={false}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </Panel>

      <Panel
        title="Latency & Packet Loss Trends"
        subtitle="Active-tower mean latency (ms) and packet loss (%)"
      >
        <div className="h-56 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={chartData} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
              <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
              <XAxis dataKey="tick" stroke="#64748b" fontSize={11} />
              <YAxis yAxisId="lat" stroke="#64748b" fontSize={11} width={44} unit="ms" />
              <YAxis
                yAxisId="loss"
                orientation="right"
                stroke="#64748b"
                fontSize={11}
                width={42}
                unit="%"
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#0f1623',
                  borderColor: '#324461',
                  fontSize: 12,
                  color: '#f1f5f9',
                }}
              />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Line
                yAxisId="lat"
                type="monotone"
                dataKey="latency"
                name="Avg Latency (ms)"
                stroke="#f59e0b"
                strokeWidth={1.8}
                dot={false}
                isAnimationActive={false}
              />
              <Line
                yAxisId="loss"
                type="monotone"
                dataKey="loss"
                name="Avg Loss (%)"
                stroke="#ef4444"
                strokeWidth={1.8}
                dot={false}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </Panel>
    </div>
  )
}
