-- Crop Yield and Irrigation Decision-Support System
-- Supabase PostgreSQL Schema & Row-Level Security (RLS)
-- Run this script once in the Supabase SQL Editor.

create extension if not exists pgcrypto;

create table if not exists public.predictions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  crop_type text not null check (crop_type in ('Rice', 'Maize', 'Cotton')),
  scenario text not null check (scenario in ('dry', 'normal', 'wet', 'custom', 'sowing_default')),
  input_parameters jsonb not null,
  predicted_yield double precision not null check (predicted_yield >= 0),
  prediction_lower double precision not null check (prediction_lower >= 0),
  prediction_upper double precision not null check (prediction_upper >= prediction_lower),
  irrigation_requirement double precision not null check (irrigation_requirement >= 0),
  status text not null default 'Low' check (status in ('Low', 'Moderate', 'High')),
  model_version text not null,
  created_at timestamptz not null default now()
);

create index if not exists idx_predictions_user_created
  on public.predictions (user_id, created_at desc);

alter table public.predictions enable row level security;

-- Role-level table grants (RLS policies below still restrict rows to auth.uid() = user_id)
grant usage on schema public to authenticated;
grant select, insert, delete on table public.predictions to authenticated;

-- Users can read only their own saved forecasts
drop policy if exists "Users can view own predictions" on public.predictions;
create policy "Users can view own predictions"
  on public.predictions
  for select
  to authenticated
  using (auth.uid() = user_id);

-- Users can insert only rows bound to their own auth.uid()
drop policy if exists "Users can insert own predictions" on public.predictions;
create policy "Users can insert own predictions"
  on public.predictions
  for insert
  to authenticated
  with check (auth.uid() = user_id);

-- Users can delete only their own saved forecasts
drop policy if exists "Users can delete own predictions" on public.predictions;
create policy "Users can delete own predictions"
  on public.predictions
  for delete
  to authenticated
  using (auth.uid() = user_id);

-- No UPDATE policy is granted so saved forecast snapshots remain immutable audit records.
