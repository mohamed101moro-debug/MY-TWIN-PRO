-- Secure Telegram account linking with expiring one-time codes.
-- This migration is additive and does not modify existing account data.

ALTER TABLE public.profiles
  ADD COLUMN IF NOT EXISTS telegram_chat_id text;

CREATE UNIQUE INDEX IF NOT EXISTS profiles_telegram_chat_id_uidx
  ON public.profiles (telegram_chat_id)
  WHERE telegram_chat_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS public.telegram_link_codes (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  code_hash text NOT NULL UNIQUE,
  expires_at timestamptz NOT NULL,
  consumed_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT telegram_link_codes_hash_format CHECK (code_hash ~ '^[0-9a-f]{64}

ALTER TABLE public.telegram_link_codes ENABLE ROW LEVEL SECURITY;
REVOKE ALL PRIVILEGES ON TABLE public.telegram_link_codes FROM PUBLIC, anon, authenticated;
GRANT ALL PRIVILEGES ON TABLE public.telegram_link_codes TO service_role;

CREATE INDEX IF NOT EXISTS telegram_link_codes_user_created_idx
  ON public.telegram_link_codes (user_id, created_at DESC);

CREATE OR REPLACE FUNCTION public.consume_telegram_link_code(
  p_code_hash text,
  p_chat_id text
)
RETURNS uuid
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO public, pg_temp
AS $function$
DECLARE
  v_code public.telegram_link_codes%ROWTYPE;
  v_user_id uuid;
BEGIN
  IF p_code_hash IS NULL OR p_code_hash !~ '^[0-9a-f]{64}$'
     OR p_chat_id IS NULL OR p_chat_id !~ '^[0-9]{1,24}$' THEN
    RETURN NULL;
  END IF;

  SELECT *
    INTO v_code
    FROM public.telegram_link_codes
   WHERE code_hash = p_code_hash
     AND consumed_at IS NULL
     AND expires_at > now()
   FOR UPDATE;

  IF NOT FOUND THEN
    RETURN NULL;
  END IF;

  v_user_id := v_code.user_id;

  IF EXISTS (
    SELECT 1
      FROM public.profiles
     WHERE telegram_chat_id = p_chat_id
       AND id <> v_user_id
  ) THEN
    RETURN NULL;
  END IF;

  UPDATE public.profiles
     SET telegram_chat_id = p_chat_id,
         updated_at = now()
   WHERE id = v_user_id
     AND status = 'active'
     AND deleted_at IS NULL
     AND deletion_started_at IS NULL
     AND (telegram_chat_id IS NULL OR telegram_chat_id = p_chat_id);

  IF NOT FOUND THEN
    RETURN NULL;
  END IF;

  UPDATE public.telegram_link_codes
     SET consumed_at = now()
   WHERE id = v_code.id
     AND consumed_at IS NULL;

  IF NOT FOUND THEN
    RETURN NULL;
  END IF;

  RETURN v_user_id;
END;
$function$;

REVOKE ALL ON FUNCTION public.consume_telegram_link_code(text, text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.consume_telegram_link_code(text, text) TO service_role;
)
);

ALTER TABLE public.telegram_link_codes ENABLE ROW LEVEL SECURITY;
REVOKE ALL PRIVILEGES ON TABLE public.telegram_link_codes FROM PUBLIC, anon, authenticated;
GRANT ALL PRIVILEGES ON TABLE public.telegram_link_codes TO service_role;

CREATE INDEX IF NOT EXISTS telegram_link_codes_user_created_idx
  ON public.telegram_link_codes (user_id, created_at DESC);

CREATE OR REPLACE FUNCTION public.consume_telegram_link_code(
  p_code_hash text,
  p_chat_id text
)
RETURNS uuid
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO public, pg_temp
AS $function$
DECLARE
  v_code public.telegram_link_codes%ROWTYPE;
  v_user_id uuid;
BEGIN
  IF p_code_hash IS NULL OR p_code_hash !~ '^[0-9a-f]{64}$'
     OR p_chat_id IS NULL OR p_chat_id !~ '^[0-9]{1,24}$' THEN
    RETURN NULL;
  END IF;

  SELECT *
    INTO v_code
    FROM public.telegram_link_codes
   WHERE code_hash = p_code_hash
     AND consumed_at IS NULL
     AND expires_at > now()
   FOR UPDATE;

  IF NOT FOUND THEN
    RETURN NULL;
  END IF;

  v_user_id := v_code.user_id;

  IF EXISTS (
    SELECT 1
      FROM public.profiles
     WHERE telegram_chat_id = p_chat_id
       AND id <> v_user_id
  ) THEN
    RETURN NULL;
  END IF;

  UPDATE public.profiles
     SET telegram_chat_id = p_chat_id,
         updated_at = now()
   WHERE id = v_user_id
     AND status = 'active'
     AND deleted_at IS NULL
     AND deletion_started_at IS NULL
     AND (telegram_chat_id IS NULL OR telegram_chat_id = p_chat_id);

  IF NOT FOUND THEN
    RETURN NULL;
  END IF;

  UPDATE public.telegram_link_codes
     SET consumed_at = now()
   WHERE id = v_code.id
     AND consumed_at IS NULL;

  IF NOT FOUND THEN
    RETURN NULL;
  END IF;

  RETURN v_user_id;
END;
$function$;

REVOKE ALL ON FUNCTION public.consume_telegram_link_code(text, text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.consume_telegram_link_code(text, text) TO service_role;
