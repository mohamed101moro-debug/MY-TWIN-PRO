-- Cover the user_id foreign key on task steps for owner-scoped lookups and cascades.
CREATE INDEX IF NOT EXISTS idx_twin_task_steps_user_id_fk
    ON public.twin_task_steps (user_id);
