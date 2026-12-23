-- Disposable-database smoke test for living-session duration/statistics triggers.
-- The transaction is rolled back, leaving no test account or rows behind.
BEGIN;

INSERT INTO public.profiles (id, status)
VALUES ('00000000-0000-4000-8000-0000000000a1', 'active');

INSERT INTO public.twin_internal_states (user_id, total_sessions, total_session_time)
VALUES ('00000000-0000-4000-8000-0000000000a1', 0, 0);

INSERT INTO public.living_sessions (
    id, user_id, started_at, ended_at, duration_seconds
) VALUES (
    '00000000-0000-4000-8000-0000000000a2',
    '00000000-0000-4000-8000-0000000000a1',
    now() - interval '120 seconds',
    NULL,
    NULL
);

UPDATE public.living_sessions
   SET ended_at = started_at + interval '120 seconds'
 WHERE id = '00000000-0000-4000-8000-0000000000a2'
   AND user_id = '00000000-0000-4000-8000-0000000000a1';

DO $assert_session_stats$
DECLARE
    v_sessions bigint;
    v_seconds bigint;
BEGIN
    SELECT total_sessions, total_session_time
      INTO v_sessions, v_seconds
      FROM public.twin_internal_states
     WHERE user_id = '00000000-0000-4000-8000-0000000000a1';

    IF v_sessions IS DISTINCT FROM 1 OR v_seconds IS DISTINCT FROM 120 THEN
        RAISE EXCEPTION
            'session_stats_trigger_contract_failed: sessions=%, seconds=%',
            v_sessions, v_seconds;
    END IF;
END;
$assert_session_stats$;

ROLLBACK;
