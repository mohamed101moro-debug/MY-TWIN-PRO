-- The living-session completion trigger updates these counters.
-- They were referenced by the existing trigger function but absent in production.
ALTER TABLE public.twin_internal_states
  ADD COLUMN IF NOT EXISTS total_sessions bigint NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS total_session_time bigint NOT NULL DEFAULT 0;

COMMENT ON COLUMN public.twin_internal_states.total_sessions IS
  'Total number of completed living sessions recorded for this Twin.';
COMMENT ON COLUMN public.twin_internal_states.total_session_time IS
  'Cumulative completed living-session duration in seconds.';
