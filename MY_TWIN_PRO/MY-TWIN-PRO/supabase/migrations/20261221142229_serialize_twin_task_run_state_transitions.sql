-- Serialize task claims, transitions, approval resolution and cancellation.
-- Every mutating path takes the owner-scoped run row lock before step/approval rows.
-- This prevents a claimed step from executing after cancellation reports success.

CREATE OR REPLACE FUNCTION public.claim_next_twin_task_step(
    p_run_id uuid, p_user_id uuid, p_lease_seconds integer DEFAULT 90
) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp
AS $$
DECLARE
    v_step public.twin_task_steps;
    v_run_status text;
BEGIN
    IF p_lease_seconds NOT BETWEEN 15 AND 300 THEN
        RAISE EXCEPTION 'invalid_lease_duration' USING errcode = '22023';
    END IF;

    SELECT status INTO v_run_status
    FROM public.twin_task_runs
    WHERE id = p_run_id AND user_id = p_user_id
    FOR UPDATE;

    IF v_run_status IS NULL OR v_run_status NOT IN ('pending', 'running') THEN
        RETURN NULL;
    END IF;

    UPDATE public.twin_task_steps
    SET status = 'failed', error_code = 'lease_retry_exhausted',
        lease_token = NULL, lease_until = NULL, finished_at = now()
    WHERE run_id = p_run_id AND user_id = p_user_id AND status = 'running'
      AND lease_until < now() AND attempts >= 3;

    IF EXISTS (
        SELECT 1 FROM public.twin_task_steps
        WHERE run_id = p_run_id AND user_id = p_user_id AND status = 'failed'
    ) THEN
        UPDATE public.twin_task_runs
        SET status = 'failed', error_code = 'step_retry_exhausted',
            updated_at = now(), completed_at = now()
        WHERE id = p_run_id AND user_id = p_user_id;
        RETURN NULL;
    END IF;

    UPDATE public.twin_task_runs
    SET status = 'running', started_at = COALESCE(started_at, now()),
        updated_at = now()
    WHERE id = p_run_id AND user_id = p_user_id
      AND status IN ('pending', 'running');

    WITH candidate AS (
        SELECT s.id
        FROM public.twin_task_steps s
        WHERE s.run_id = p_run_id AND s.user_id = p_user_id
          AND (s.status = 'pending' OR (s.status = 'running' AND s.lease_until < now()))
          AND s.attempts < 3
          AND NOT EXISTS (
              SELECT 1
              FROM unnest(s.depends_on) dep
              LEFT JOIN public.twin_task_steps parent
                ON parent.run_id = s.run_id AND parent.step_key = dep
              WHERE parent.id IS NULL OR parent.status <> 'completed'
          )
        ORDER BY s.created_at, s.step_key
        FOR UPDATE SKIP LOCKED
        LIMIT 1
    )
    UPDATE public.twin_task_steps s
    SET status = 'running', attempts = s.attempts + 1,
        lease_token = gen_random_uuid(),
        lease_until = now() + make_interval(secs => p_lease_seconds),
        started_at = COALESCE(s.started_at, now()), error_code = NULL
    FROM candidate c
    WHERE s.id = c.id
    RETURNING s.* INTO v_step;

    IF v_step.id IS NULL THEN
        RETURN NULL;
    END IF;
    RETURN to_jsonb(v_step);
END;
$$;

CREATE OR REPLACE FUNCTION public.transition_twin_task_step(
    p_step_id uuid, p_run_id uuid, p_user_id uuid, p_lease_token uuid,
    p_status text, p_approval_id uuid DEFAULT NULL, p_output jsonb DEFAULT NULL,
    p_error_code text DEFAULT NULL
) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp
AS $$
DECLARE
    v_step public.twin_task_steps;
    v_run_status text;
BEGIN
    IF p_status NOT IN ('completed', 'waiting_approval', 'failed') THEN
        RAISE EXCEPTION 'invalid_step_transition' USING errcode = '22023';
    END IF;

    SELECT status INTO v_run_status
    FROM public.twin_task_runs
    WHERE id = p_run_id AND user_id = p_user_id
    FOR UPDATE;

    IF v_run_status IS NULL THEN
        RAISE EXCEPTION 'task_run_not_found' USING errcode = 'P0002';
    END IF;
    IF v_run_status <> 'running' THEN
        RAISE EXCEPTION 'task_run_not_running' USING errcode = '40001';
    END IF;

    UPDATE public.twin_task_steps
    SET status = p_status, approval_id = p_approval_id, output = p_output,
        error_code = left(p_error_code, 100), lease_token = NULL, lease_until = NULL,
        finished_at = CASE WHEN p_status IN ('completed', 'failed') THEN now() ELSE NULL END
    WHERE id = p_step_id AND run_id = p_run_id AND user_id = p_user_id
      AND status = 'running' AND lease_token = p_lease_token
    RETURNING * INTO v_step;

    IF v_step.id IS NULL THEN
        RAISE EXCEPTION 'task_step_lease_lost' USING errcode = '40001';
    END IF;

    IF p_status = 'failed' THEN
        UPDATE public.twin_task_runs
        SET status = 'failed', error_code = left(p_error_code, 100),
            updated_at = now(), completed_at = now()
        WHERE id = p_run_id AND user_id = p_user_id;
    ELSIF p_status = 'waiting_approval' THEN
        UPDATE public.twin_task_runs
        SET status = 'waiting_approval', updated_at = now()
        WHERE id = p_run_id AND user_id = p_user_id;
    ELSE
        SELECT CASE
            WHEN EXISTS (
                SELECT 1 FROM public.twin_task_steps
                WHERE run_id = p_run_id AND user_id = p_user_id AND status = 'failed'
            ) THEN 'failed'
            WHEN EXISTS (
                SELECT 1 FROM public.twin_task_steps
                WHERE run_id = p_run_id AND user_id = p_user_id AND status = 'waiting_approval'
            ) THEN 'waiting_approval'
            WHEN NOT EXISTS (
                SELECT 1 FROM public.twin_task_steps
                WHERE run_id = p_run_id AND user_id = p_user_id AND status <> 'completed'
            ) THEN 'completed'
            ELSE 'running'
        END INTO v_run_status;

        UPDATE public.twin_task_runs
        SET status = v_run_status, updated_at = now(),
            completed_at = CASE WHEN v_run_status IN ('completed', 'failed') THEN now() ELSE NULL END
        WHERE id = p_run_id AND user_id = p_user_id;
    END IF;

    RETURN to_jsonb(v_step);
END;
$$;

CREATE OR REPLACE FUNCTION public.resolve_twin_task_approval_step(
    p_approval_id uuid, p_user_id uuid, p_succeeded boolean,
    p_output jsonb DEFAULT NULL, p_error_code text DEFAULT NULL
) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp
AS $$
DECLARE
    v_step public.twin_task_steps;
    v_run_status text;
    v_run_id uuid;
BEGIN
    SELECT run_id INTO v_run_id
    FROM public.twin_task_steps
    WHERE approval_id = p_approval_id AND user_id = p_user_id
      AND status = 'waiting_approval'
    LIMIT 1;

    IF v_run_id IS NULL THEN
        RETURN NULL;
    END IF;

    SELECT status INTO v_run_status
    FROM public.twin_task_runs
    WHERE id = v_run_id AND user_id = p_user_id
    FOR UPDATE;

    IF v_run_status IS NULL OR v_run_status <> 'waiting_approval' THEN
        RETURN NULL;
    END IF;

    UPDATE public.twin_task_steps
    SET status = CASE WHEN p_succeeded THEN 'completed' ELSE 'failed' END,
        output = p_output, error_code = left(p_error_code, 100),
        finished_at = now(), approval_id = NULL
    WHERE approval_id = p_approval_id AND user_id = p_user_id
      AND status = 'waiting_approval'
    RETURNING * INTO v_step;

    IF v_step.id IS NULL THEN
        RETURN NULL;
    END IF;

    SELECT CASE
        WHEN EXISTS (
            SELECT 1 FROM public.twin_task_steps
            WHERE run_id = v_step.run_id AND user_id = p_user_id AND status = 'failed'
        ) THEN 'failed'
        WHEN EXISTS (
            SELECT 1 FROM public.twin_task_steps
            WHERE run_id = v_step.run_id AND user_id = p_user_id AND status = 'waiting_approval'
        ) THEN 'waiting_approval'
        WHEN NOT EXISTS (
            SELECT 1 FROM public.twin_task_steps
            WHERE run_id = v_step.run_id AND user_id = p_user_id AND status <> 'completed'
        ) THEN 'completed'
        ELSE 'running'
    END INTO v_run_status;

    UPDATE public.twin_task_runs
    SET status = v_run_status, updated_at = now(),
        completed_at = CASE WHEN v_run_status IN ('completed', 'failed') THEN now() ELSE NULL END
    WHERE id = v_step.run_id AND user_id = p_user_id;

    RETURN jsonb_build_object('step', to_jsonb(v_step), 'run_status', v_run_status);
END;
$$;

CREATE OR REPLACE FUNCTION public.cancel_twin_task_run(
    p_run_id uuid, p_user_id uuid
) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp
AS $$
DECLARE
    v_run_status text;
BEGIN
    SELECT status INTO v_run_status
    FROM public.twin_task_runs
    WHERE id = p_run_id AND user_id = p_user_id
    FOR UPDATE;

    IF v_run_status IS NULL OR v_run_status NOT IN ('pending', 'running', 'waiting_approval') THEN
        RETURN false;
    END IF;

    IF EXISTS (
        SELECT 1 FROM public.twin_task_steps
        WHERE run_id = p_run_id AND user_id = p_user_id AND status = 'running'
    ) THEN
        RETURN false;
    END IF;

    -- Lock associated approvals before deciding to cancel. This serializes against
    -- the approved -> executing claim in ApprovalService.
    PERFORM 1
    FROM public.action_approvals a
    JOIN public.twin_task_steps s
      ON s.approval_id = a.id AND s.user_id = p_user_id
    WHERE s.run_id = p_run_id AND a.user_id = p_user_id
    FOR UPDATE OF a;

    IF EXISTS (
        SELECT 1
        FROM public.action_approvals a
        JOIN public.twin_task_steps s
          ON s.approval_id = a.id AND s.user_id = p_user_id
        WHERE s.run_id = p_run_id AND a.user_id = p_user_id
          AND a.status IN ('executing', 'executed')
    ) THEN
        RETURN false;
    END IF;

    UPDATE public.action_approvals
    SET status = 'denied', resolved_at = now()
    WHERE user_id = p_user_id
      AND id IN (
          SELECT approval_id FROM public.twin_task_steps
          WHERE run_id = p_run_id AND user_id = p_user_id AND approval_id IS NOT NULL
      )
      AND status IN ('pending', 'approved');

    UPDATE public.twin_task_steps
    SET status = 'cancelled', lease_token = NULL, lease_until = NULL,
        finished_at = now(), approval_id = NULL
    WHERE run_id = p_run_id AND user_id = p_user_id
      AND status IN ('pending', 'running', 'waiting_approval');

    UPDATE public.twin_task_runs
    SET status = 'cancelled', updated_at = now(), completed_at = now()
    WHERE id = p_run_id AND user_id = p_user_id;

    RETURN true;
END;
$$;

REVOKE ALL ON FUNCTION public.claim_next_twin_task_step(uuid, uuid, integer) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.transition_twin_task_step(uuid, uuid, uuid, uuid, text, uuid, jsonb, text) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.resolve_twin_task_approval_step(uuid, uuid, boolean, jsonb, text) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.cancel_twin_task_run(uuid, uuid) FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION public.claim_next_twin_task_step(uuid, uuid, integer) TO service_role;
GRANT EXECUTE ON FUNCTION public.transition_twin_task_step(uuid, uuid, uuid, uuid, text, uuid, jsonb, text) TO service_role;
GRANT EXECUTE ON FUNCTION public.resolve_twin_task_approval_step(uuid, uuid, boolean, jsonb, text) TO service_role;
GRANT EXECUTE ON FUNCTION public.cancel_twin_task_run(uuid, uuid) TO service_role;
