CREATE OR REPLACE FUNCTION public.update_twin_session_stats()
RETURNS trigger
LANGUAGE plpgsql
SET search_path TO 'public', 'pg_temp'
AS $function$
BEGIN
  UPDATE public.twin_internal_states
     SET total_sessions = COALESCE(total_sessions, 0) + 1,
         total_session_time = COALESCE(total_session_time, 0) + COALESCE(NEW.duration_seconds, 0),
         updated_at = now()
   WHERE user_id = NEW.user_id;

  RETURN NEW;
END;
$function$;
