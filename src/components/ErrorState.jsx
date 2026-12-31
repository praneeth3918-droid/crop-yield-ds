import { AlertTriangle, RefreshCw } from 'lucide-react';

export default function ErrorState({ title = 'Something went wrong', message, onRetry, retryLabel = 'Try again' }) {
  return (
    <div
      className="surface-card p-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4"
      role="alert"
      style={{
        backgroundColor: 'var(--color-danger-soft)',
        borderColor: 'var(--color-danger)',
      }}
    >
      <div className="flex items-start gap-3 min-w-0">
        <AlertTriangle
          size={18}
          strokeWidth={1.75}
          aria-hidden="true"
          className="mt-0.5 shrink-0"
          style={{ color: 'var(--color-danger)' }}
        />
        <div className="min-w-0 space-y-1">
          <h3 className="text-sm font-semibold" style={{ color: 'var(--color-danger)' }}>
            {title}
          </h3>
          <p className="text-sm break-words" style={{ color: 'var(--color-ink)' }}>
            {message}
          </p>
        </div>
      </div>
      {onRetry && (
        <button type="button" className="btn shrink-0" onClick={onRetry}>
          <RefreshCw size={15} strokeWidth={1.75} aria-hidden="true" />
          {retryLabel}
        </button>
      )}
    </div>
  );
}
