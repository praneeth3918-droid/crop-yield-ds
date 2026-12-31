import { createClient } from '@supabase/supabase-js';

const supabaseUrl = (import.meta.env.VITE_SUPABASE_URL || '').trim();
const supabaseAnonKey = (import.meta.env.VITE_SUPABASE_ANON_KEY || '').trim();

const looksPlaceholder =
  !supabaseUrl ||
  !supabaseAnonKey ||
  supabaseUrl.includes('YOUR_PROJECT_REF') ||
  supabaseAnonKey.includes('YOUR_SUPABASE_ANON_KEY');

export const isSupabaseConfigured = !looksPlaceholder;

export const supabase = isSupabaseConfigured
  ? createClient(supabaseUrl, supabaseAnonKey, {
      auth: {
        persistSession: true,
        autoRefreshToken: true,
        detectSessionInUrl: true,
      },
    })
  : null;

export async function signInWithEmail(email, password) {
  if (!supabase) {
    return { data: null, error: new Error('Supabase is not configured. Running in guest mode.') };
  }
  return supabase.auth.signInWithPassword({ email, password });
}

export async function signUpWithEmail(email, password) {
  if (!supabase) {
    return { data: null, error: new Error('Supabase is not configured. Running in guest mode.') };
  }
  return supabase.auth.signUp({ email, password });
}

export async function signOutUser() {
  if (!supabase) return { error: null };
  return supabase.auth.signOut();
}

export async function savePredictionRecord(userId, result) {
  if (!supabase) {
    return { data: null, error: new Error('Supabase is not configured. Sign in once keys are set to save forecasts.') };
  }
  const payload = {
    user_id: userId,
    crop_type: result.crop,
    scenario: result.scenario_info?.scenario || 'sowing_default',
    input_parameters: {
      state: result.location?.state,
      district: result.location?.district,
      season: result.season,
      weather: result.inputs_used?.weather,
      soil: result.inputs_used?.soil,
      irrigation_only: result.inputs_used?.irrigation_only,
      field_sources: result.inputs_used?.field_sources,
      risk_reasons: result.risk?.reasons,
      irrigation_summary: {
        net_requirement_mm: result.irrigation?.net_requirement_mm,
        gross_requirement_mm: result.irrigation?.gross_requirement_mm,
        gross_m3_per_ha: result.irrigation?.gross_m3_per_ha,
        total_volume_m3: result.irrigation?.total_volume_m3,
        frequency_days: result.irrigation?.frequency_days,
        gross_per_event_mm: result.irrigation?.gross_per_event_mm,
      },
    },
    predicted_yield: result.prediction.yield_t_ha,
    prediction_lower: result.prediction.lower_t_ha,
    prediction_upper: result.prediction.upper_t_ha,
    irrigation_requirement: result.irrigation.gross_requirement_mm,
    status: result.risk.level,
    model_version: result.model_version,
  };
  return supabase.from('predictions').insert(payload).select().single();
}

export async function fetchPredictionHistory({ userId, page = 1, pageSize = 10 }) {
  if (!supabase || !userId) {
    return { data: [], count: 0, error: null };
  }
  const from = (page - 1) * pageSize;
  const to = from + pageSize - 1;
  return supabase
    .from('predictions')
    .select('*', { count: 'exact' })
    .eq('user_id', userId)
    .order('created_at', { ascending: false })
    .range(from, to);
}

export async function deletePredictionRecord(id, userId) {
  if (!supabase || !userId) {
    return { error: new Error('Not authenticated.') };
  }
  return supabase.from('predictions').delete().eq('id', id).eq('user_id', userId);
}
