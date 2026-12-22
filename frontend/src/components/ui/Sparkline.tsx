interface SparklineProps {
  data: Array<number | null>
  color?: string
  fillColor?: string
  height?: number
  width?: number
  domain?: [number, number]
  className?: string
  showEndDot?: boolean
}

/**
 * Lightweight zero-dependency inline SVG sparkline for live telemetry KPIs.
 * Splits path segments on null/NaN values instead of coercing missing readings to zero.
 * Renders nothing when fewer than 2 finite samples exist so history is never fabricated.
 */
export function Sparkline({
  data,
  color = '#22d3ee',
  fillColor,
  height = 24,
  width = 88,
  domain,
  className = '',
  showEndDot = true,
}: SparklineProps) {
  const validValues = data.filter((v): v is number => v !== null && Number.isFinite(v))
  if (validValues.length < 2 || data.length < 2) {
    return null
  }

  const rawMin = domain ? domain[0] : Math.min(...validValues)
  const rawMax = domain ? domain[1] : Math.max(...validValues)
  const span = rawMax - rawMin
  const padTop = 3
  const padBottom = 3
  const innerHeight = Math.max(height - padTop - padBottom, 4)

  const xStep = width / (data.length - 1)
  const toY = (val: number) => {
    if (span <= 0) return padTop + innerHeight / 2
    const ratio = (val - rawMin) / span
    const clamped = Math.max(0, Math.min(1, ratio))
    return padTop + innerHeight * (1 - clamped)
  }

  const segments: Array<Array<{ x: number; y: number }>> = []
  let current: Array<{ x: number; y: number }> = []

  for (let i = 0; i < data.length; i++) {
    const val = data[i]
    if (val === null || !Number.isFinite(val)) {
      if (current.length > 0) {
        segments.push(current)
        current = []
      }
      continue
    }
    current.push({ x: Number((i * xStep).toFixed(2)), y: Number(toY(val).toFixed(2)) })
  }
  if (current.length > 0) {
    segments.push(current)
  }

  const lastPoint = segments[segments.length - 1]?.[segments[segments.length - 1]!.length - 1]
  const baselineY = Number((height - 1).toFixed(2))

  return (
    <svg
      aria-hidden="true"
      viewBox={`0 0 ${width} ${height}`}
      preserveAspectRatio="none"
      className={`overflow-visible shrink-0 ${className}`}
      style={{ width: '100%', height }}
    >
      {fillColor &&
        segments.map((seg, idx) => {
          if (seg.length < 2) return null
          const line = seg.map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x},${p.y}`).join(' ')
          const first = seg[0]!
          const last = seg[seg.length - 1]!
          const areaPath = `${line} L${last.x},${baselineY} L${first.x},${baselineY} Z`
          return <path key={`fill-${idx}`} d={areaPath} fill={fillColor} />
        })}

      {segments.map((seg, idx) => {
        if (seg.length < 2) return null
        const line = seg.map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x},${p.y}`).join(' ')
        return (
          <path
            key={`line-${idx}`}
            d={line}
            fill="none"
            stroke={color}
            strokeWidth="1.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        )
      })}

      {showEndDot && lastPoint && (
        <circle cx={lastPoint.x} cy={lastPoint.y} r="2.2" fill={color} />
      )}
    </svg>
  )
}
