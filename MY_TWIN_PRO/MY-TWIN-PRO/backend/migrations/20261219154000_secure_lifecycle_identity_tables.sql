-- Restrict lifecycle receipts and durable entity identity to trusted backend operations.
-- Both tables are empty at application time; identity ownership is tied to Supabase Auth.

ALTER TABLE public.lifecycle_intention_receipts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.lifecycle_intention_receipts FORCE ROW LEVEL SECURITY;
ALTER TABLE public.twin_entity_identity ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.twin_entity_identity FORCE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE public.lifecycle_intention_receipts FROM PUBLIC, anon, authenticated;
REVOKE ALL ON TABLE public.twin_entity_identity FROM PUBLIC, anon, authenticated;
GRANT ALL ON TABLE public.lifecycle_intention_receipts TO service_role;
GRANT ALL ON TABLE public.twin_entity_identity TO service_role;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conrelid = 'public.twin_entity_identity'::regclass
      AND conname = 'twin_entity_identity_user_id_fkey'
  ) THEN
    ALTER TABLE public.twin_entity_identity
      ADD CONSTRAINT twin_entity_identity_user_id_fkey
      FOREIGN KEY (user_id) REFERENCES auth.users(id) ON DELETE CASCADE;
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conrelid = 'public.lifecycle_intention_receipts'::regclass
      AND conname = 'lifecycle_intention_receipts_user_id_fkey'
  ) THEN
    ALTER TABLE public.lifecycle_intention_receipts
      ADD CONSTRAINT lifecycle_intention_receipts_user_id_fkey
      FOREIGN KEY (user_id) REFERENCES auth.users(id) ON DELETE CASCADE;
  END IF;
END
$$;

COMMENT ON TABLE public.lifecycle_intention_receipts IS
  'Private atomic lifecycle idempotency ledger. Backend service_role only; not a second Twin State store.';
COMMENT ON TABLE public.twin_entity_identity IS
  'Private canonical digital entity identity root. Backend service_role only; one stable identity per authenticated user.';
