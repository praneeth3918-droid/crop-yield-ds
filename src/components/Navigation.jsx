import { BarChart3, BookOpen, CloudRain, History, SlidersHorizontal } from 'lucide-react';

export const TABS = [
  { id: 'forecast', label: 'Forecast & Irrigation', icon: SlidersHorizontal },
  { id: 'explainability', label: 'Explainability', icon: BarChart3 },
  { id: 'scenarios', label: 'Scenarios', icon: CloudRain },
  { id: 'history', label: 'History', icon: History },
  { id: 'methodology', label: 'Methodology', icon: BookOpen },
];

export default function Navigation({ activeTab, onChangeTab }) {
  const handleKeyDown = (e, idx) => {
    if (e.key === 'ArrowRight') {
      e.preventDefault();
      onChangeTab(TABS[(idx + 1) % TABS.length].id);
    } else if (e.key === 'ArrowLeft') {
      e.preventDefault();
      onChangeTab(TABS[(idx - 1 + TABS.length) % TABS.length].id);
    } else if (e.key === 'Home') {
      e.preventDefault();
      onChangeTab(TABS[0].id);
    } else if (e.key === 'End') {
      e.preventDefault();
      onChangeTab(TABS[TABS.length - 1].id);
    }
  };

  return (
    <nav
      aria-label="Dashboard sections"
      style={{
        backgroundColor: 'var(--color-paper-3)',
        borderBottom: '1px solid var(--color-rule)',
      }}
    >
      <div className="max-w-[1360px] mx-auto px-4 sm:px-6 lg:px-8">
        <div
          role="tablist"
          aria-label="Primary dashboard views"
          className="flex items-center gap-1.5 py-2 overflow-x-auto"
        >
          {TABS.map((tab, idx) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                id={`tab-${tab.id}`}
                role="tab"
                type="button"
                aria-selected={active}
                aria-controls={`panel-${tab.id}`}
                tabIndex={active ? 0 : -1}
                onClick={() => onChangeTab(tab.id)}
                onKeyDown={(e) => handleKeyDown(e, idx)}
                className="inline-flex items-center gap-2 px-3.5 min-h-[38px] text-[13px] sm:text-sm font-medium rounded-[6px] whitespace-nowrap shrink-0 cursor-pointer transition-colors duration-150"
                style={{
                  backgroundColor: active ? 'var(--color-accent)' : 'var(--color-paper-2)',
                  color: active ? 'var(--color-accent-ink)' : 'var(--color-ink-2)',
                  border: active ? '1px solid var(--color-focus)' : '1px solid var(--color-rule)',
                  fontWeight: active ? 600 : 500,
                }}
              >
                <Icon size={15} strokeWidth={1.75} aria-hidden="true" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>
      </div>
    </nav>
  );
}
