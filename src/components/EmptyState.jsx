import { Inbox } from 'lucide-react';

export default function EmptyState({ title, description, actionLabel, onAction, icon: Icon = Inbox }) {
  return (
    <div className="surface-card p-8 flex flex-col items-center justify-center text-center gap-3">
      <div
        className="w-10 h-10 flex items-center justify-center rounded-[6px]"
        style={{
          backgroundColor: 'var(--color-paper-3)',
          border: '1px solid var(--color-rule)',
          color: 'var(--color-muted)',
        }}
      >
        <Icon size={20} strokeWidth={1.75} aria-hidden="true" />
      </div>
      <div className="max-w-md space-y-1">
        <h3 className="text-[15px] font-semibold" style={{ color: 'var(--color-ink)' }}>
          {title}
        </h3>
        <p className="text-sm" style={{ color: 'var(--color-muted)' }}>
          {description}
        </p>
      </div>
      {actionLabel && onAction && (
        <button type="button" className="btn btn-primary mt-1" onClick={onAction}>
          {actionLabel}
        </button>
      )}
    </div>
  );
}
