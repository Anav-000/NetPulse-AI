import type { ReactNode } from 'react'
import { AlertCircle, Inbox, Loader2 } from 'lucide-react'

export function KpiCard({
  label,
  value,
  sublabel,
  tone = 'default',
  icon,
}: {
  label: string
  value: string
  sublabel?: string
  tone?: 'default' | 'healthy' | 'warning' | 'critical' | 'info'
  icon?: ReactNode
}) {
  const toneClass =
    tone === 'healthy'
      ? 'text-status-healthy'
      : tone === 'warning'
        ? 'text-status-degraded'
        : tone === 'critical'
          ? 'text-status-outage'
          : tone === 'info'
            ? 'text-status-info'
            : 'text-text-primary'

  return (
    <div className="rounded-lg border border-border-subtle bg-surface px-3.5 py-3 flex flex-col gap-1 min-w-0">
      <div className="flex items-start justify-between gap-2">
        <span className="text-[11px] font-medium uppercase tracking-wide text-text-muted leading-tight">
          {label}
        </span>
        {icon && <span className="text-text-muted shrink-0 mt-0.5">{icon}</span>}
      </div>
      <div className={`text-xl font-semibold font-mono tabular-nums leading-tight ${toneClass}`}>
        {value}
      </div>
      {sublabel && (
        <span className="text-[11px] text-text-secondary leading-snug">{sublabel}</span>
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
}: {
  title?: string
  subtitle?: string
  actions?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <section
      className={`rounded-lg border border-border-subtle bg-surface flex flex-col min-w-0 ${className}`}
    >
      {(title || actions) && (
        <header className="px-4 py-3 border-b border-border-subtle flex items-center justify-between gap-3 flex-wrap">
          <div className="min-w-0">
            {title && (
              <h2 className="text-sm font-semibold text-text-primary tracking-tight">
                {title}
              </h2>
            )}
            {subtitle && (
              <p className="text-xs text-text-muted mt-0.5">{subtitle}</p>
            )}
          </div>
          {actions && <div className="flex items-center gap-2 shrink-0">{actions}</div>}
        </header>
      )}
      <div className="p-4 flex-1 min-w-0">{children}</div>
    </section>
  )
}

export function Badge({
  children,
  className = 'bg-surface-elevated text-text-secondary border-border-subtle',
}: {
  children: ReactNode
  className?: string
}) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px] font-medium whitespace-nowrap ${className}`}
    >
      {children}
    </span>
  )
}

export function LoadingState({ label = 'Loading telemetry...' }: { label?: string }) {
  return (
    <div
      role="status"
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
      <Inbox className="h-6 w-6 text-text-muted mb-2" aria-hidden="true" />
      <p className="text-sm font-medium text-text-primary">{title}</p>
      <p className="text-xs text-text-secondary mt-1 max-w-sm">{description}</p>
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
        <p className="text-sm font-medium text-red-300">{title}</p>
        <p className="text-xs text-red-200/80 mt-0.5 break-words">{message}</p>
        {onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="mt-2.5 rounded border border-red-400/50 bg-red-500/15 px-2.5 py-1 text-xs font-medium text-red-200 hover:bg-red-500/25 focus-visible:outline-2 focus-visible:outline-red-400"
          >
            Retry
          </button>
        )}
      </div>
    </div>
  )
}
