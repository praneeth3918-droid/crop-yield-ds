export default function LoadingState({ message = 'Loading…', rows = 4 }) {
  return (
    <div className="surface-card p-5" role="status" aria-live="polite">
      <p className="text-sm font-medium mb-4" style={{ color: 'var(--color-muted)' }}>
        {message}
      </p>
      <div className="space-y-3" aria-hidden="true">
        {Array.from({ length: rows }).map((_, i) => (
          <div
            key={i}
            className="skeleton h-8"
            style={{ width: i === rows - 1 ? '62%' : '100%' }}
          />
        ))}
      </div>
    </div>
  );
}
