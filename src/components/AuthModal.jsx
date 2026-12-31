import { useEffect, useRef, useState } from 'react';
import { Info, X } from 'lucide-react';
import { signInWithEmail, signUpWithEmail } from '../lib/supabase';

function formatAuthError(err) {
  const code = String(err?.code || '').toLowerCase();
  const msg = String(err?.message || '');
  const lower = msg.toLowerCase();
  if (
    code === 'over_email_send_rate_limit' ||
    lower.includes('email rate limit exceeded') ||
    lower.includes('rate limit')
  ) {
    return 'Too many auth emails sent recently. Please wait a bit before retrying, or sign in if you already have an account.';
  }
  if (code === 'email_address_invalid' || (lower.includes('email address') && lower.includes('invalid'))) {
    return 'Please enter a valid email address from a real domain (test domains like example.com are rejected).';
  }
  return msg || 'Authentication failed. Try again.';
}

export default function AuthModal({ open, onClose, isSupabaseConfigured, onSuccess }) {
  const dialogRef = useRef(null);
  const [mode, setMode] = useState('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const resetForm = () => {
    setMode('login');
    setEmail('');
    setPassword('');
    setSubmitting(false);
    setError('');
    setNotice('');
  };

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (open && !dlg.open) {
      resetForm();
      dlg.showModal();
    } else if (!open && dlg.open) {
      dlg.close();
      resetForm();
    }
  }, [open]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (submitting) return;
    setError('');
    setNotice('');
    if (!email.trim() || password.length < 6) {
      setError('Enter a valid email address and a password of at least 6 characters.');
      return;
    }
    setSubmitting(true);
    try {
      const fn = mode === 'login' ? signInWithEmail : signUpWithEmail;
      const { data, error: authErr } = await fn(email.trim(), password);
      if (authErr) {
        setError(formatAuthError(authErr));
      } else if (mode === 'signup' && !data?.session) {
        setNotice('Account created. Check your email inbox to confirm your address before signing in.');
      } else {
        setPassword('');
        onSuccess?.(data?.user || null);
        onClose();
      }
    } catch (err) {
      setError(formatAuthError(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <dialog
      ref={dialogRef}
      onClose={onClose}
      onClick={(e) => {
        if (e.target === dialogRef.current) onClose();
      }}
      aria-labelledby="auth-modal-title"
    >
      <div className="p-5 sm:p-6">
        <div className="flex items-start justify-between gap-3 pb-4" style={{ borderBottom: '1px solid var(--color-rule)' }}>
          <div>
            <h2 id="auth-modal-title" className="text-lg font-semibold tracking-[-0.02em]">
              {isSupabaseConfigured ? (mode === 'login' ? 'Sign In' : 'Create Account') : 'Guest Mode Active'}
            </h2>
            <p className="text-sm mt-0.5" style={{ color: 'var(--color-muted)' }}>
              {isSupabaseConfigured
                ? 'Save forecasts privately to your Supabase account.'
                : 'Forecasts, SHAP explanations, and scenarios work fully without an account.'}
            </p>
          </div>
          <button
            type="button"
            className="btn min-h-[34px] px-2"
            onClick={onClose}
            aria-label="Close dialog"
          >
            <X size={16} strokeWidth={1.75} aria-hidden="true" />
          </button>
        </div>

        {!isSupabaseConfigured ? (
          <div className="mt-4 space-y-4">
            <div
              className="p-3.5 rounded-[6px] flex items-start gap-2.5 text-sm"
              style={{
                backgroundColor: 'var(--color-water-soft)',
                border: '1px solid var(--color-water)',
                color: 'var(--color-ink)',
              }}
            >
              <Info size={16} strokeWidth={1.75} aria-hidden="true" className="mt-0.5 shrink-0" style={{ color: 'var(--color-water)' }} />
              <p>
                Add <code className="mono-num text-xs">VITE_SUPABASE_URL</code> and{' '}
                <code className="mono-num text-xs">VITE_SUPABASE_ANON_KEY</code> to your{' '}
                <code className="mono-num text-xs">.env</code> file (or Vercel environment variables) and run{' '}
                <code className="mono-num text-xs">sql/schema.sql</code> to enable login and saved History.
              </p>
            </div>
            <button type="button" className="btn btn-primary w-full" onClick={onClose}>
              Continue as Guest
            </button>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="mt-4 space-y-4" noValidate>
            <div className="grid grid-cols-2 gap-1.5 p-1 surface-inset">
              <button
                type="button"
                disabled={submitting}
                className="min-h-[34px] rounded-[4px] text-sm font-medium cursor-pointer transition-colors duration-150 disabled:opacity-55 disabled:cursor-not-allowed"
                style={{
                  backgroundColor: mode === 'login' ? 'var(--color-paper-2)' : 'transparent',
                  color: mode === 'login' ? 'var(--color-ink)' : 'var(--color-muted)',
                  border: mode === 'login' ? '1px solid var(--color-rule)' : '1px solid transparent',
                }}
                onClick={() => { setMode('login'); setError(''); setNotice(''); }}
              >
                Sign In
              </button>
              <button
                type="button"
                disabled={submitting}
                className="min-h-[34px] rounded-[4px] text-sm font-medium cursor-pointer transition-colors duration-150 disabled:opacity-55 disabled:cursor-not-allowed"
                style={{
                  backgroundColor: mode === 'signup' ? 'var(--color-paper-2)' : 'transparent',
                  color: mode === 'signup' ? 'var(--color-ink)' : 'var(--color-muted)',
                  border: mode === 'signup' ? '1px solid var(--color-rule)' : '1px solid transparent',
                }}
                onClick={() => { setMode('signup'); setError(''); setNotice(''); }}
              >
                Sign Up
              </button>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="auth-email" className="block text-[13px] font-medium" style={{ color: 'var(--color-ink-2)' }}>
                Email address
              </label>
              <input
                id="auth-email"
                name="email"
                type="email"
                autoComplete="email"
                spellCheck={false}
                placeholder="name@example.com…"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                className="w-full h-10 px-3 text-sm"
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="auth-password" className="block text-[13px] font-medium" style={{ color: 'var(--color-ink-2)' }}>
                Password
              </label>
              <input
                id="auth-password"
                name="password"
                type="password"
                autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                placeholder="At least 6 characters…"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                minLength={6}
                required
                className="w-full h-10 px-3 text-sm"
              />
            </div>

            {error && (
              <p
                role="alert"
                className="text-sm p-2.5 rounded-[6px]"
                style={{
                  backgroundColor: 'var(--color-danger-soft)',
                  border: '1px solid var(--color-danger)',
                  color: 'var(--color-danger)',
                }}
              >
                {error}
              </p>
            )}

            {notice && (
              <p
                role="status"
                aria-live="polite"
                className="text-sm p-2.5 rounded-[6px]"
                style={{
                  backgroundColor: 'var(--color-green-soft)',
                  border: '1px solid var(--color-green)',
                  color: 'var(--color-green)',
                }}
              >
                {notice}
              </p>
            )}

            <button type="submit" className="btn btn-primary w-full" disabled={submitting}>
              {submitting
                ? (mode === 'login' ? 'Signing in…' : 'Creating account…')
                : (mode === 'login' ? 'Sign In' : 'Create Account')}
            </button>
          </form>
        )}
      </div>
    </dialog>
  );
}
