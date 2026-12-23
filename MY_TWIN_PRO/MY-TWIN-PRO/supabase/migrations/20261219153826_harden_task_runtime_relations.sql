-- Tighten the durable task DAG's owner relationships and execution boundary.
-- The task tables were verified empty before applying this additive constraint migration.

ALTER TABLE public.twin_task_runs
  ADD CONSTRAINT twin_task_runs_id_user_id_key UNIQUE (id, user_id);

ALTER TABLE public.twin_task_steps
  ADD CONSTRAINT twin_task_steps_run_owner_fkey
  FOREIGN KEY (run_id, user_id)
  REFERENCES public.twin_task_runs(id, user_id)
  ON DELETE CASCADE;

ALTER TABLE public.twin_task_steps
  ADD CONSTRAINT twin_task_steps_approval_fkey
  FOREIGN KEY (approval_id)
  REFERENCES public.action_approvals(id)
  ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_twin_task_steps_run_owner
  ON public.twin_task_steps(run_id, user_id);

ALTER TABLE public.twin_task_runs FORCE ROW LEVEL SECURITY;
ALTER TABLE public.twin_task_steps FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS twin_task_runs_select_own ON public.twin_task_runs;
CREATE POLICY twin_task_runs_select_own ON public.twin_task_runs
  FOR SELECT TO authenticated USING ((SELECT auth.uid()) = user_id);

DROP POLICY IF EXISTS twin_task_steps_select_own ON public.twin_task_steps;
CREATE POLICY twin_task_steps_select_own ON public.twin_task_steps
  FOR SELECT TO authenticated USING ((SELECT auth.uid()) = user_id);

REVOKE ALL ON TABLE public.twin_task_runs, public.twin_task_steps FROM PUBLIC, anon, authenticated;
GRANT SELECT ON TABLE public.twin_task_runs, public.twin_task_steps TO authenticated;
GRANT ALL ON TABLE public.twin_task_runs, public.twin_task_steps TO service_role;
