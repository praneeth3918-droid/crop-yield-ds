import { LogIn, LogOut, Moon, Sprout, Sun, User } from 'lucide-react';

export default function Header({
  theme,
  onToggleTheme,
  user,
  isSupabaseConfigured,
  onOpenAuth,
  onSignOut,
  apiHealth,
}) {
  return (
    <header
      className="sticky top-0 z-30"
      style={{
        backgroundColor: 'var(--color-paper-2)',
        borderBottom: '1px solid var(--color-rule)',
      }}
    >
      <div className="max-w-[1360px] mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <div
            className="w-9 h-9 rounded-[6px] flex items-center justify-center shrink-0"
            style={{
              backgroundColor: 'var(--color-accent)',
              color: 'var(--color-accent-ink)',
              border: '1px solid var(--color-focus)',
            }}
          >
            <Sprout size={19} strokeWidth={1.9} aria-hidden="true" />
          </div>
          <div className="min-w-0">
            <h1 className="text-[15px] sm:text-[17px] font-semibold tracking-[-0.02em] truncate leading-tight">
              Crop Yield and Irrigation Decision-Support System
            </h1>
            <p className="hidden sm:block text-xs truncate" style={{ color: 'var(--color-muted)' }}>
              {apiHealth?.districts_count
                ? `${apiHealth.districts_count} districts across Telangana, AP, Maharashtra, and Karnataka`
                : 'Sowing-time yield forecasting and FAO-56 irrigation planning'}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            className="btn px-2.5 sm:px-3"
            onClick={onToggleTheme}
            aria-label={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
            title={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
          >
            {theme === 'dark' ? (
              <Sun size={16} strokeWidth={1.75} aria-hidden="true" />
            ) : (
              <Moon size={16} strokeWidth={1.75} aria-hidden="true" />
            )}
            <span className="hidden md:inline">{theme === 'dark' ? 'Light' : 'Dark'}</span>
          </button>

          {user ? (
            <div className="flex items-center gap-2">
              <span
                className="hidden sm:inline-flex items-center gap-1.5 px-2.5 min-h-[38px] text-xs rounded-[6px] max-w-[200px] truncate"
                style={{
                  backgroundColor: 'var(--color-green-soft)',
                  color: 'var(--color-green)',
                  border: '1px solid var(--color-green)',
                }}
                title={user.email}
              >
                <User size={14} strokeWidth={1.75} aria-hidden="true" className="shrink-0" />
                <span className="truncate">{user.email}</span>
              </span>
              <button type="button" className="btn px-2.5 sm:px-3" onClick={onSignOut}>
                <LogOut size={15} strokeWidth={1.75} aria-hidden="true" />
                <span className="hidden sm:inline">Sign Out</span>
              </button>
            </div>
          ) : (
            <button
              type="button"
              className="btn px-2.5 sm:px-3"
              onClick={onOpenAuth}
              title={isSupabaseConfigured ? 'Sign in to save forecasts' : 'Guest mode active — configure Supabase to enable accounts'}
            >
              <LogIn size={15} strokeWidth={1.75} aria-hidden="true" />
              <span className="hidden sm:inline">
                {isSupabaseConfigured ? 'Sign In' : 'Guest Mode'}
              </span>
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
