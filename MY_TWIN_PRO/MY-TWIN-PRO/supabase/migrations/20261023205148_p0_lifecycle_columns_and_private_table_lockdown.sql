ALTER TABLE public.profiles
  ADD COLUMN IF NOT EXISTS status text NOT NULL DEFAULT 'active';
ALTER TABLE public.profiles
  ADD COLUMN IF NOT EXISTS deleted_at timestamptz;
ALTER TABLE public.profiles
  ADD COLUMN IF NOT EXISTS deletion_started_at timestamptz;
UPDATE public.profiles
  SET status = 'active'
  WHERE status IS NULL OR btrim(status) = '';
ALTER TABLE public.profiles
  ALTER COLUMN status SET DEFAULT 'active',
  ALTER COLUMN status SET NOT NULL;

ALTER TABLE public.twin_internal_states ENABLE ROW LEVEL SECURITY;
REVOKE ALL PRIVILEGES ON TABLE public.twin_internal_states FROM PUBLIC, anon, authenticated;
ALTER TABLE public.twin_events ENABLE ROW LEVEL SECURITY;
REVOKE ALL PRIVILEGES ON TABLE public.twin_events FROM PUBLIC, anon, authenticated;
ALTER TABLE public.identity_versions ENABLE ROW LEVEL SECURITY;
REVOKE ALL PRIVILEGES ON TABLE public.identity_versions FROM PUBLIC, anon, authenticated;
