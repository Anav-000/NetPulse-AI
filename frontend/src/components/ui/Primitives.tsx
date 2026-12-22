import type { ComponentProps, ReactNode } from 'react'
import { AlertCircle, Inbox, Loader2 } from 'lucide-react'
import { Sparkline } from './Sparkline'

export type KpiTone = 'default' | 'healthy' | 'warning' | 'critical' | 'info'

const KPI_TONE_STYLES: Record<
  KpiTone,
  { value: string; accentBar: string; stroke: string; fill: string }
> = {
  default: {
    value: 'text-text-primary',
    accentBar: 'bg-border-strong',
    stroke: '#22d3ee',
    fill: 'rgba(34, 211, 238, 0.12)',
  },
  healthy: {
    value: 'text-status-healthy',
    accentBar: 'bg-status-healthy',
    stroke: '#10b981',
    fill: 'rgba(16, 185, 129, 0.12)',
  },
  warning: {
    value: 'text-status-degraded',
    accentBar: 'bg-status-degraded',
    stroke: '#f59e0b',
    fill: 'rgba(245, 158, 11, 0.12)',
  },
  critical: {
    value: 'text-status-outage',
    accentBar: 'bg-status-outage',
    stroke: '#ef4444',
    fill: 'rgba(239, 68, 68, 0.14)',
  },
  info: {
    value: 'text-status-info',
    accentBar: 'bg-status-info',
    stroke: '#22d3ee',
    fill: 'rgba(34, 211, 238, 0.12)',
  },
}

export function KpiCard({
  label,
  value,
  sublabel,
  tone = 'default',
  icon,
  sparklineData,
  sparklineDomain,
  title,
}: {
  label: string
  value: string
  sublabel?: string
  tone?: KpiTone
  icon?: ReactNode
  sparklineData?: Array<number | null>
  sparklineDomain?: [number, number]
  title?: string
}) {
  const styles = KPI_TONE_STYLES[tone]
  const hasSparkline = sparklineData !== undefined && sparklineData.filter((v) => v !== null).length >= 2

  return (
    <div
      title={title}
      className="noc-card relative overflow-hidden rounded-lg px-3.5 py-2.5 flex flex-col justify-between gap-1 min-w-0 transition-colors hover:border-border-strong"
    >
      <span
        aria-hidden="true"
        className={`absolute inset-x-0 top-0 h-[2px] opacity-80 ${styles.accentBar}`}
      />
      <div className="flex items-start justify-between gap-2">
        <span className="text-[11px] font-medium uppercase tracking-[0.04em] text-text-muted leading-tight">
          {label}
        </span>
        {icon && <span className="text-text-muted shrink-0 mt-0.5">{icon}</span>}
      </div>

      <div className="flex items-end justify-between gap-2">
        <div className={`text-xl font-semibold font-mono tabular-nums leading-none tracking-tight ${styles.value}`}>
          {value}
        </div>
        {hasSparkline && sparklineData && (
          <div className="w-16 shrink-0" aria-hidden="true">
            <Sparkline
              data={sparklineData}
              color={styles.stroke}
              fillColor={styles.fill}
              height={22}
              width={64}
              domain={sparklineDomain}
            />
          </div>
        )}
      </div>

      {sublabel && (
        <span className="text-[11px] text-text-secondary leading-snug truncate" title={sublabel}>
          {sublabel}
        </span>
      )}
    </div>
  )
}

export function Panel({
  title,
  subtitle,
  actions,
  children,
  className = '',
  compact = false,
}: {
  title?: string
  subtitle?: string
  actions?: ReactNode
  children: ReactNode
  className?: string
  compact?: boolean
}) {
  return (
    <section
      className={`noc-card rounded-lg flex flex-col min-w-0 ${className}`}
    >
      {(title || actions) && (
        <header
          className={`${compact ? 'px-3.5 py-2.5' : 'px-4 py-3'} border-b border-border-subtle flex items-center justify-between gap-3 flex-wrap`}
        >
          <div className="min-w-0">
            {title && (
              <h2 className="text-[13px] font-semibold text-text-primary tracking-tight leading-snug">
                {title}
              </h2>
            )}
            {subtitle && (
              <p className="text-[11px] text-text-muted mt-0.5 leading-snug">{subtitle}</p>
            )}
          </div>
          {actions && <div className="flex items-center gap-2 shrink-0 flex-wrap">{actions}</div>}
        </header>
      )}
      <div className={`${compact ? 'p-3' : 'p-4'} flex-1 min-w-0`}>{children}</div>
    </section>
  )
}

export type ButtonVariant = 'secondary' | 'primary' | 'danger' | 'success' | 'ghost'

const BUTTON_VARIANTS: Record<ButtonVariant, string> = {
  secondary:
    'border border-border-subtle bg-surface-elevated text-text-primary hover:border-border-strong hover:bg-[#1b273d]',
  primary:
    'border border-accent/80 bg-accent text-white hover:bg-accent-hover shadow-sm',
  danger:
    'border border-red-500/40 bg-red-500/12 text-red-200 hover:bg-red-500/20 hover:border-red-400/60',
  success:
    'border border-emerald-500/45 bg-emerald-500/15 text-emerald-200 hover:bg-emerald-500/25 hover:border-emerald-400/65',
  ghost:
    'border border-transparent bg-transparent text-text-secondary hover:text-text-primary hover:bg-surface-elevated',
}

export function Button({
  variant = 'secondary',
  size = 'sm',
  className = '',
  type = 'button',
  ...props
}: ComponentProps<'button'> & {
  variant?: ButtonVariant
  size?: 'xs' | 'sm'
}) {
  const sizeClass =
    size === 'xs'
      ? 'px-2 py-1 text-[11px] gap-1 rounded'
      : 'px-2.5 py-1.5 text-xs gap-1.5 rounded-md'

  return (
    <button
      type={type}
      className={`inline-flex items-center justify-center font-medium transition-colors disabled:opacity-45 disabled:pointer-events-none cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent ${sizeClass} ${BUTTON_VARIANTS[variant]} ${className}`}
      {...props}
    />
  )
}

export function Badge({
  children,
  className = 'bg-surface-elevated text-text-secondary border-border-subtle',
  title,
}: {
  children: ReactNode
  className?: string
  title?: string
}) {
  return (
    <span
      title={title}
      className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px] font-medium whitespace-nowrap leading-none ${className}`}
    >
      {children}
    </span>
  )
}

export function LoadingState({ label = 'Loading telemetry...' }: { label?: string }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="flex items-center justify-center gap-2.5 py-12 text-sm text-text-secondary"
    >
      <Loader2 className="h-4 w-4 animate-spin text-accent" aria-hidden="true" />
      <span>{label}</span>
    </div>
  )
}

export function EmptyState({
  title,
  description,
}: {
  title: string
  description: string
}) {
  return (
    <div className="flex flex-col items-center justify-center py-10 px-4 text-center">
      <div className="h-10 w-10 rounded-full border border-border-subtle bg-surface-elevated flex items-center justify-center mb-2.5">
        <Inbox className="h-5 w-5 text-text-muted" aria-hidden="true" />
      </div>
      <p className="text-sm font-medium text-text-primary">{title}</p>
      <p className="text-xs text-text-secondary mt-1 max-w-sm leading-relaxed">{description}</p>
    </div>
  )
}

export function ErrorState({
  title = 'Unable to load data',
  message,
  onRetry,
}: {
  title?: string
  message: string
  onRetry?: () => void
}) {
  return (
    <div
      role="alert"
      className="rounded-lg border border-red-500/40 bg-red-500/10 p-4 flex items-start gap-3"
    >
      <AlertCircle className="h-4 w-4 text-red-400 shrink-0 mt-0.5" aria-hidden="true" />
      <div className="flex-1 min-w-0">
        <p className="text-sm font-medium text-red-200">{title}</p>
        <p className="text-xs text-red-200/80 mt-0.5 break-words">{message}</p>
        {onRetry && (
          <Button
            variant="danger"
            size="xs"
            onClick={onRetry}
            className="mt-2.5"
          >
            Retry
          </Button>
        )}
      </div>
    </div>
  )
}
