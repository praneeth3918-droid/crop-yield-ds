import { Fragment, useCallback, useEffect, useState } from 'react';
import { ChevronDown, ChevronLeft, ChevronRight, ChevronUp, History as HistoryIcon, Lock, RefreshCw, Trash2 } from 'lucide-react';
import { deletePredictionRecord, fetchPredictionHistory } from '../lib/supabase';
import { formatDateTime, formatNum, getRiskStyles, SCENARIO_LABELS } from '../lib/format';
import EmptyState from './EmptyState';
import ErrorState from './ErrorState';
import LoadingState from './LoadingState';

const PAGE_SIZE = 10;

export default function History({ user, isSupabaseConfigured, onOpenAuth, refreshSignal }) {
  const [rows, setRows] = useState([]);
  const [totalCount, setTotalCount] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [expandedId, setExpandedId] = useState(null);
  const [deletingId, setDeletingId] = useState(null);

  const loadHistory = useCallback(async (targetPage = page) => {
    if (!isSupabaseConfigured || !user) return;
    setLoading(true);
    setError('');
    try {
      const { data, count, error: dbErr } = await fetchPredictionHistory({
        userId: user.id,
        page: targetPage,
        pageSize: PAGE_SIZE,
      });
      if (dbErr) throw dbErr;
      setRows(data || []);
      setTotalCount(count || 0);
    } catch (err) {
      setError(err.message || 'Could not load forecast history.');
    } finally {
      setLoading(false);
    }
  }, [isSupabaseConfigured, user, page]);

  useEffect(() => {
    loadHistory(page);
  }, [loadHistory, page, refreshSignal]);

  const handleDelete = async (id) => {
    if (!window.confirm('Delete this saved forecast record permanently?')) return;
    setDeletingId(id);
    setError('');
    try {
      const { error: delErr } = await deletePredictionRecord(id, user.id);
      if (delErr) throw delErr;
      await loadHistory(page);
    } catch (err) {
      setError(err.message || 'Failed to delete record.');
    } finally {
      setDeletingId(null);
    }
  };

  if (!isSupabaseConfigured) {
    return (
      <EmptyState
        icon={Lock}
        title="Guest mode active (History disabled)"
        description="Configure VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY and run sql/schema.sql to enable user accounts and private forecast history with Row-Level Security."
        actionLabel="View Setup Details"
        onAction={onOpenAuth}
      />
    );
  }

  if (!user) {
    return (
      <EmptyState
        icon={Lock}
        title="Sign in to view saved forecasts"
        description="Each account can view, save, and delete only its own forecast records via Supabase Row-Level Security."
        actionLabel="Sign In"
        onAction={onOpenAuth}
      />
    );
  }

  const totalPages = Math.max(1, Math.ceil(totalCount / PAGE_SIZE));

  return (
    <div className="space-y-4">
      <div className="surface-card overflow-hidden">
        <div
          className="px-5 py-3.5 flex flex-wrap items-center justify-between gap-2"
          style={{
            backgroundColor: 'var(--color-paper-3)',
            borderBottom: '1px solid var(--color-rule)',
          }}
        >
          <div>
            <h2 className="text-[16px] font-semibold">Saved forecast history</h2>
            <p className="text-xs mt-0.5 mono-num" style={{ color: 'var(--color-muted)' }}>
              {totalCount} saved record{totalCount === 1 ? '' : 's'} for {user.email}
            </p>
          </div>
          <button type="button" className="btn min-h-[34px] text-xs" onClick={() => loadHistory(page)} disabled={loading}>
            <RefreshCw size={14} strokeWidth={1.75} aria-hidden="true" />
            Refresh
          </button>
        </div>

        {error && (
          <div className="p-4">
            <ErrorState title="History error" message={error} onRetry={() => loadHistory(page)} />
          </div>
        )}

        {loading && (
          <div className="p-4">
            <LoadingState message="Loading saved forecasts…" rows={4} />
          </div>
        )}

        {!loading && !error && rows.length === 0 && (
          <div className="p-6">
            <EmptyState
              icon={HistoryIcon}
              title="No saved forecasts yet"
              description="Run a forecast on the Forecast & Irrigation tab and click Save Forecast to store it here."
            />
          </div>
        )}

        {!loading && !error && rows.length > 0 && (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-sm border-collapse">
                <thead>
                  <tr style={{ borderBottom: '1px solid var(--color-rule-strong)', backgroundColor: 'var(--color-paper-2)' }}>
                    <th className="py-2.5 px-4 text-left text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>Date</th>
                    <th className="py-2.5 px-4 text-left text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>District</th>
                    <th className="py-2.5 px-4 text-left text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>Crop</th>
                    <th className="py-2.5 px-4 text-left text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>Scenario</th>
                    <th className="py-2.5 px-4 text-right text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>Yield (t/ha)</th>
                    <th className="py-2.5 px-4 text-right text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>Irrigation (mm)</th>
                    <th className="py-2.5 px-4 text-left text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>Status</th>
                    <th className="py-2.5 px-4 text-right text-[13px] font-medium" style={{ color: 'var(--color-muted)' }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r) => {
                    const isOpen = expandedId === r.id;
                    const rs = getRiskStyles(r.status);
                    const params = r.input_parameters || {};
                    return (
                      <Fragment key={r.id}>
                        <tr style={{ borderBottom: '1px solid var(--color-rule)' }}>
                          <td className="py-2.5 px-4 text-xs mono-num whitespace-nowrap" style={{ color: 'var(--color-muted)' }}>
                            {formatDateTime(r.created_at)}
                          </td>
                          <td className="py-2.5 px-4 text-[13px]" style={{ color: 'var(--color-ink)' }}>
                            {params.district || '—'}
                          </td>
                          <td className="py-2.5 px-4 text-[13px] font-medium" style={{ color: 'var(--color-ink)' }}>
                            {r.crop_type}
                          </td>
                          <td className="py-2.5 px-4 text-[13px]" style={{ color: 'var(--color-ink-2)' }}>
                            {SCENARIO_LABELS[r.scenario] || r.scenario}
                          </td>
                          <td className="py-2.5 px-4 text-right mono-num text-[13px]" style={{ color: 'var(--color-ink)' }}>
                            {formatNum(r.predicted_yield, 2)}
                          </td>
                          <td className="py-2.5 px-4 text-right mono-num text-[13px]" style={{ color: 'var(--color-ink-2)' }}>
                            {formatNum(r.irrigation_requirement, 0)}
                          </td>
                          <td className="py-2.5 px-4">
                            <span
                              className="inline-flex px-2 py-0.5 text-xs font-medium rounded-[6px]"
                              style={{ backgroundColor: rs.bg, color: rs.fg, border: `1px solid ${rs.border}` }}
                            >
                              {r.status}
                            </span>
                          </td>
                          <td className="py-2.5 px-4">
                            <div className="flex items-center justify-end gap-1.5">
                              <button
                                type="button"
                                className="btn min-h-[30px] px-2 text-xs"
                                aria-expanded={isOpen}
                                aria-label={isOpen ? 'Hide record details' : 'Show record details'}
                                onClick={() => setExpandedId(isOpen ? null : r.id)}
                              >
                                {isOpen ? <ChevronUp size={14} aria-hidden="true" /> : <ChevronDown size={14} aria-hidden="true" />}
                                <span>Details</span>
                              </button>
                              <button
                                type="button"
                                className="btn btn-danger min-h-[30px] px-2 text-xs"
                                aria-label="Delete saved record"
                                disabled={deletingId === r.id}
                                onClick={() => handleDelete(r.id)}
                              >
                                <Trash2 size={13} aria-hidden="true" />
                              </button>
                            </div>
                          </td>
                        </tr>
                        {isOpen && (
                          <tr style={{ backgroundColor: 'var(--color-paper-3)', borderBottom: '1px solid var(--color-rule)' }}>
                            <td colSpan={8} className="p-4 text-xs space-y-2">
                              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                                <div>
                                  <span style={{ color: 'var(--color-muted)' }}>Location & season</span>
                                  <p className="font-medium mt-0.5">{params.state}, {params.district} ({params.season})</p>
                                </div>
                                <div>
                                  <span style={{ color: 'var(--color-muted)' }}>90% interval</span>
                                  <p className="mono-num font-medium mt-0.5">
                                    {formatNum(r.prediction_lower, 2)} to {formatNum(r.prediction_upper, 2)} t/ha
                                  </p>
                                </div>
                                <div>
                                  <span style={{ color: 'var(--color-muted)' }}>Model version</span>
                                  <p className="mono-num font-medium mt-0.5">{r.model_version}</p>
                                </div>
                              </div>
                              {params.irrigation_summary && (
                                <p style={{ color: 'var(--color-ink-2)' }} className="mono-num">
                                  Net irrigation: {formatNum(params.irrigation_summary.net_requirement_mm, 0)} mm | Gross per ha:{' '}
                                  {formatNum(params.irrigation_summary.gross_m3_per_ha, 0)} m³/ha | Total vol:{' '}
                                  {formatNum(params.irrigation_summary.total_volume_m3, 0)} m³
                                </p>
                              )}
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div
              className="px-5 py-3 flex items-center justify-between gap-2 text-xs"
              style={{ borderTop: '1px solid var(--color-rule)' }}
            >
              <span className="mono-num" style={{ color: 'var(--color-muted)' }}>
                Page {page} of {totalPages}
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  className="btn min-h-[32px] px-2.5 text-xs"
                  disabled={page <= 1 || loading}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  <ChevronLeft size={14} aria-hidden="true" />
                  Previous
                </button>
                <button
                  type="button"
                  className="btn min-h-[32px] px-2.5 text-xs"
                  disabled={page >= totalPages || loading}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                >
                  Next
                  <ChevronRight size={14} aria-hidden="true" />
                </button>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
