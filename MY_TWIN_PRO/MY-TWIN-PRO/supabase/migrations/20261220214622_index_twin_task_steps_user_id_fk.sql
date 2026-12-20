-- Complete the owner-side index coverage for the twin_task_steps -> profiles FK.
-- The table is currently empty; this additive index supports efficient FK checks
-- and profile cascade operations as task-step volume grows.
CREATE INDEX IF NOT EXISTS idx_twin_task_steps_user_id_fk
    ON public.twin_task_steps (user_id);
